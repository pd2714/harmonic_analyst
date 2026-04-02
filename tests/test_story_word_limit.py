from harmonic_reasoner.story_builder import count_words, enforce_segment_word_limit


def test_enforce_segment_word_limit_trims_long_summary():
    text = (
        "This opening segment establishes the tonic, broadens through a predominant expansion, "
        "leans into dominant preparation, and then continues with several extra explanatory phrases "
        "that should be compressed so the final on-screen story remains concise and readable."
    )

    limited = enforce_segment_word_limit(text, max_words=20)

    assert count_words(limited) <= 20
    assert limited.endswith(".")
