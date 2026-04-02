from harmonic_reasoner.parser import parse_musicxml


def test_parse_musicxml_extracts_note_events(simple_progression_path):
    score, events = parse_musicxml(simple_progression_path)

    assert score is not None
    assert len(events) == 13
    assert events[0].pitch_name == "C4"
    assert events[0].onset_qtr == 0.0
    assert events[0].measure == 1
    assert {event.part for event in events} == {"Part 1"}

