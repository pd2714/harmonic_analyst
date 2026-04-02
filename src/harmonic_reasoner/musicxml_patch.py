import copy
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

from harmonic_reasoner.annotation_mapping import AnnotationEvent, TextAnnotationEvent
from harmonic_reasoner.config import MuseScoreAnnotationConfig
from harmonic_reasoner.models import AnalysisResult


@dataclass
class MeasureContext:
    element: ET.Element
    divisions: int


@dataclass
class SourceMusicXML:
    raw_text: str
    root: ET.Element
    doctype: str | None


def patch_musicxml_annotations(
    input_path: str | Path,
    output_path: str | Path,
    annotation_events: list[AnnotationEvent],
    text_annotation_events: list[TextAnnotationEvent] | None,
    analysis_result: AnalysisResult,
    config: MuseScoreAnnotationConfig,
) -> Path:
    source = load_source_musicxml(input_path)
    original_part_list = copy.deepcopy(source.root.find("part-list"))
    part_contexts = _build_part_contexts(source.root)

    analyses_by_slice = {analysis.slice_id: analysis for analysis in analysis_result.per_slice_results}
    for event in annotation_events:
        analysis = analyses_by_slice.get(event.slice_id)
        if analysis is None:
            continue

        if config.show_chord_symbols and analysis.best_candidate is not None and event.chord_symbol:
            _insert_annotation_node(
                part_contexts[event.chord_anchor.part_index],
                event.chord_anchor.measure_index,
                event.chord_anchor.anchor_offset,
                _build_harmony_node(analysis.best_candidate),
            )

        if config.show_roman_numerals and event.roman_numeral:
            _insert_annotation_node(
                part_contexts[event.roman_anchor.part_index],
                event.roman_anchor.measure_index,
                event.roman_anchor.anchor_offset,
                _build_words_direction(
                    event.roman_numeral,
                    placement=config.roman_placement,
                    font_size=config.roman_font_size,
                    relative_y=config.roman_relative_y,
                    default_y=config.roman_default_y,
                ),
            )

        if event.confidence_text:
            confidence_text = event.confidence_text
            _insert_annotation_node(
                part_contexts[event.roman_anchor.part_index],
                event.roman_anchor.measure_index,
                event.roman_anchor.anchor_offset,
                _build_words_direction(
                    confidence_text,
                    placement="below",
                    font_size=8 if config.confidence_as_small_text else None,
                ),
            )

    for event in text_annotation_events or []:
        _insert_annotation_node(
            part_contexts[event.anchor.part_index],
            event.anchor.measure_index,
            event.anchor.anchor_offset,
            _build_words_direction(
                event.text,
                placement=event.placement,
                font_size=event.font_size,
                horizontal_align=event.horizontal_align,
                relative_y=event.relative_y,
                default_x=event.default_x,
                default_y=event.default_y,
                justify=event.justify,
                color=event.color,
                font_style=event.font_style,
            ),
        )

    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    _restore_part_list(source.root, original_part_list)
    _write_musicxml(destination, source.root, source.doctype)
    return destination


def load_source_musicxml(input_path: str | Path) -> SourceMusicXML:
    path = Path(input_path)
    if path.suffix.lower() == ".mxl":
        raw_text = _read_mxl_root_xml(path)
    else:
        raw_text = path.read_text(encoding="utf-8")

    doctype = _extract_doctype(raw_text)
    root = ET.fromstring(raw_text)
    return SourceMusicXML(raw_text=raw_text, root=root, doctype=doctype)


def _read_mxl_root_xml(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        container = ET.fromstring(archive.read("META-INF/container.xml"))
        rootfile = container.find(".//rootfile")
        if rootfile is None:
            raise ValueError(f"Unable to locate root MusicXML file inside {path}.")
        full_path = rootfile.attrib.get("full-path")
        if not full_path:
            raise ValueError(f"MusicXML container for {path} does not define a root file.")
        return archive.read(full_path).decode("utf-8", errors="replace")


def _extract_doctype(raw_text: str) -> str | None:
    match = re.search(r"(<!DOCTYPE[^>]*>)", raw_text, flags=re.DOTALL)
    return match.group(1) if match else None


def _build_part_contexts(root: ET.Element) -> list[dict[int, MeasureContext]]:
    contexts: list[dict[int, MeasureContext]] = []
    for part in root.findall("part"):
        divisions = 1
        measures: dict[int, MeasureContext] = {}
        for measure_index, measure in enumerate(part.findall("measure")):
            attributes = measure.find("attributes")
            if attributes is not None:
                divisions_node = attributes.find("divisions")
                if divisions_node is not None and divisions_node.text:
                    divisions = int(float(divisions_node.text))
            measures[measure_index] = MeasureContext(element=measure, divisions=divisions)
        contexts.append(measures)
    return contexts


def _restore_part_list(root: ET.Element, original_part_list: ET.Element | None) -> None:
    if original_part_list is None:
        return

    current_part_list = root.find("part-list")
    if current_part_list is not None:
        part_list_index = list(root).index(current_part_list)
        root.remove(current_part_list)
    else:
        part_list_index = 0
    root.insert(part_list_index, copy.deepcopy(original_part_list))


def _insert_annotation_node(
    part_context: dict[int, MeasureContext],
    measure_index: int,
    anchor_offset_qtr: float,
    node: ET.Element,
) -> None:
    context = part_context.get(measure_index)
    if context is None:
        return

    target_divisions = int(round(anchor_offset_qtr * context.divisions))
    insert_index = _find_insert_index(context.element, target_divisions)
    context.element.insert(insert_index, node)


def _find_insert_index(measure: ET.Element, target_divisions: int) -> int:
    current_time = 0
    children = list(measure)
    for index, child in enumerate(children):
        tag = _local_name(child.tag)
        if tag == "backup":
            current_time -= _duration_value(child)
            continue
        if tag == "forward":
            current_time += _duration_value(child)
            continue
        if tag != "note":
            continue

        note_onset = current_time
        if note_onset >= target_divisions:
            return index

        if child.find("chord") is None:
            current_time += _duration_value(child)

    for index in range(len(children) - 1, -1, -1):
        if _local_name(children[index].tag) != "barline":
            return index + 1
    return len(children)


def _duration_value(node: ET.Element) -> int:
    duration = node.find("duration")
    if duration is None or duration.text is None:
        return 0
    return int(float(duration.text))


def _build_words_direction(
    text: str,
    placement: str = "below",
    font_size: int | None = None,
    horizontal_align: str | None = None,
    relative_y: int | None = None,
    default_x: float | None = None,
    default_y: float | None = None,
    justify: str | None = None,
    color: str | None = None,
    font_style: str | None = None,
) -> ET.Element:
    direction = ET.Element("direction", {"placement": placement})
    direction_type = ET.SubElement(direction, "direction-type")
    attrs = {}
    if font_size is not None:
        attrs["font-size"] = str(font_size)
    if horizontal_align is not None:
        attrs["halign"] = horizontal_align
    if relative_y is not None:
        attrs["relative-y"] = str(relative_y)
    if default_x is not None:
        attrs["default-x"] = str(int(default_x) if float(default_x).is_integer() else default_x)
    if default_y is not None:
        attrs["default-y"] = str(int(default_y) if float(default_y).is_integer() else default_y)
    if justify is not None:
        attrs["justify"] = justify
    if color is not None:
        attrs["color"] = color
    if font_style is not None:
        attrs["font-style"] = font_style
    words = ET.SubElement(direction_type, "words", attrs)
    words.text = text
    return direction


def _build_harmony_node(candidate) -> ET.Element:
    harmony = ET.Element("harmony")
    root = ET.SubElement(harmony, "root")
    root_step, root_alter = _pitch_components(candidate.root)
    ET.SubElement(root, "root-step").text = root_step
    if root_alter is not None:
        ET.SubElement(root, "root-alter").text = str(root_alter)

    kind = ET.SubElement(harmony, "kind")
    kind.text = _musicxml_kind(candidate)

    inversion_number = _inversion_number(candidate.inversion)
    if inversion_number is not None:
        ET.SubElement(harmony, "inversion").text = str(inversion_number)

    bass_name = _bass_pitch_name(candidate)
    if bass_name is not None and bass_name != candidate.root:
        bass_step, bass_alter = _pitch_components(bass_name)
        bass = ET.SubElement(harmony, "bass")
        ET.SubElement(bass, "bass-step").text = bass_step
        if bass_alter is not None:
            ET.SubElement(bass, "bass-alter").text = str(bass_alter)

    return harmony


def _pitch_components(name: str) -> tuple[str, int | None]:
    if len(name) >= 2 and name[1] in {"#", "-"}:
        return name[0], 1 if name[1] == "#" else -1
    return name[0], None


def _musicxml_kind(candidate) -> str:
    if candidate.quality == "major" and candidate.seventh_quality is None:
        return "major"
    if candidate.quality == "minor" and candidate.seventh_quality is None:
        return "minor"
    if candidate.quality == "diminished" and candidate.seventh_quality is None:
        return "diminished"
    if candidate.quality == "augmented" and candidate.seventh_quality is None:
        return "augmented"
    if candidate.quality == "major" and candidate.seventh_quality == "minor7":
        return "dominant"
    if candidate.quality == "major" and candidate.seventh_quality == "major7":
        return "major-seventh"
    if candidate.quality == "minor" and candidate.seventh_quality == "minor7":
        return "minor-seventh"
    if candidate.quality == "diminished" and candidate.seventh_quality == "minor7":
        return "half-diminished"
    if candidate.quality == "diminished" and candidate.seventh_quality == "diminished7":
        return "diminished-seventh"
    return "major"


def _inversion_number(inversion: str | None) -> int | None:
    return {
        "root": 0,
        "first": 1,
        "second": 2,
        "third": 3,
    }.get(inversion)


def _bass_pitch_name(candidate) -> str | None:
    intervals = {
        "major": [0, 4, 7],
        "minor": [0, 3, 7],
        "diminished": [0, 3, 6],
        "augmented": [0, 4, 8],
    }.get(candidate.quality, [0, 4, 7]).copy()

    if candidate.seventh_quality == "minor7":
        intervals.append(10)
    elif candidate.seventh_quality == "major7":
        intervals.append(11)
    elif candidate.seventh_quality == "diminished7":
        intervals.append(9)

    inversion_index = _inversion_number(candidate.inversion)
    if inversion_index is None or inversion_index >= len(intervals):
        return None

    base_step, base_alter = _pitch_components(candidate.root)
    chroma = {
        ("C", None): 0,
        ("C", 1): 1,
        ("D", -1): 1,
        ("D", None): 2,
        ("D", 1): 3,
        ("E", -1): 3,
        ("E", None): 4,
        ("F", None): 5,
        ("F", 1): 6,
        ("G", -1): 6,
        ("G", None): 7,
        ("G", 1): 8,
        ("A", -1): 8,
        ("A", None): 9,
        ("A", 1): 10,
        ("B", -1): 10,
        ("B", None): 11,
    }[(base_step, base_alter)]
    target_pc = (chroma + intervals[inversion_index]) % 12
    preferred_names = {
        0: "C",
        1: "C#",
        2: "D",
        3: "E-",
        4: "E",
        5: "F",
        6: "F#",
        7: "G",
        8: "A-",
        9: "A",
        10: "B-",
        11: "B",
    }
    return preferred_names[target_pc]


def _write_musicxml(destination: Path, root: ET.Element, doctype: str | None) -> None:
    xml_text = ET.tostring(root, encoding="unicode")
    pieces = ['<?xml version="1.0" encoding="utf-8"?>']
    if doctype:
        pieces.append(doctype)
    pieces.append(xml_text)
    destination.write_text("\n".join(pieces) + "\n", encoding="utf-8")


def _local_name(tag: str) -> str:
    return tag.split("}", 1)[-1]
