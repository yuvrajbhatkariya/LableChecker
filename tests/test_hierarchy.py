from app.ingestion.hierarchy import flatten, parse, strip_noise


def _records(blocks):
    return flatten(parse(blocks))


def test_basic_hierarchy_and_citations():
    records = _records(
        [
            {"text": "CHAPTER II - General", "page": 1},
            {"text": "1. General requirements", "page": 1},
            {"text": "(1) Every package shall carry", "page": 1},
            {"text": "(a) the name of food;", "page": 1},
            {"text": "(b) the net quantity.", "page": 1},
        ]
    )
    assert [row["cite"] for row in records] == ["1", "1(1)", "1(1)(a)", "1(1)(b)"]


def test_short_amendment_legal_stems_are_not_removed_as_noise():
    blocks = []
    for page in range(1, 4):
        blocks.append(
            {
                "text": "Provided that—",
                "page": page,
                "bbox": [30, 30, 300, 50],
                "page_size": [600, 800],
            }
        )
    assert all(line == "Provided that—" for line, _ in strip_noise(blocks))


def test_repeated_header_removed_only_with_top_or_bottom_position():
    blocks = [
        {
            "text": "FOOD SAFETY AND STANDARDS GAZETTE",
            "page": page,
            "bbox": [20, 10, 500, 30],
            "page_size": [600, 800],
        }
        for page in range(1, 4)
    ]
    assert strip_noise(blocks) == []


def test_repeated_text_without_position_is_not_silently_removed():
    blocks = [{"text": "Repeated legal sentence", "page": page} for page in range(1, 4)]
    assert len(strip_noise(blocks)) == 3


def test_page_numbers_are_removed():
    assert strip_noise([{"text": "Page 3 of 10", "page": 3}]) == []


def test_rule_counter_recovers_after_false_number_jump():
    records = _records(
        [
            {"text": "1. First regulation", "page": 1},
            {"text": "5. This is a numbered sentence in the body", "page": 1},
            {"text": "2. Second regulation", "page": 2},
            {"text": "3. Third regulation", "page": 3},
        ]
    )
    assert [row["cite"] for row in records if row["level"] == "rule"] == ["1", "2", "3"]


def test_rule_counter_resets_at_new_chapter():
    records = _records(
        [
            {"text": "CHAPTER I", "page": 1},
            {"text": "1. First chapter rule", "page": 1},
            {"text": "CHAPTER II", "page": 2},
            {"text": "1. Second chapter rule", "page": 2},
        ]
    )
    assert [row["cite"] for row in records if row["level"] == "rule"] == ["1", "1"]
    assert records[-1]["path"] == "Chapter II > Reg 1"


def test_proviso_attaches_to_subrule_not_last_clause():
    records = _records(
        [
            {"text": "1. Labelling", "page": 1},
            {"text": "(1) A package shall contain:", "page": 1},
            {"text": "(a) the name;", "page": 1},
            {"text": "(b) the address.", "page": 1},
            {"text": "Provided that the following exception applies.", "page": 1},
        ]
    )
    by_cite = {row["cite"]: row for row in records}
    assert "Provided that" in by_cite["1(1)"]["text"]
    assert "Provided that" not in by_cite["1(1)(b)"]["text"]


def test_inline_subrules_are_split_from_rule_heading():
    records = _records(
        [
            {"text": "1. General requirements.- (1) Every package shall carry information.", "page": 1},
            {"text": "(2) The information shall be legible.", "page": 1},
        ]
    )
    assert [row["cite"] for row in records] == ["1", "1(1)", "1(2)"]


def test_inline_letter_clauses_are_split_after_semicolon():
    records = _records(
        [
            {"text": "1. General requirements", "page": 1},
            {"text": "(1) Details shall include: (a) name; (b) address; and (c) quantity.", "page": 1},
        ]
    )
    assert "1(1)(a)" in {row["cite"] for row in records}
    assert "1(1)(b)" in {row["cite"] for row in records}
    assert "1(1)(c)" in {row["cite"] for row in records}


def test_h_then_i_are_sibling_clauses_when_h_does_not_introduce_list():
    records = _records(
        [
            {"text": "1. General", "page": 1},
            {"text": "(1) Conditions", "page": 1},
            {"text": "(h) the previous condition;", "page": 1},
            {"text": "(i) the next condition.", "page": 1},
        ]
    )
    assert "1(1)(h)" in {row["cite"] for row in records}
    assert "1(1)(i)" in {row["cite"] for row in records}
    assert "1(1)(h)(i)" not in {row["cite"] for row in records}


def test_h_then_i_and_ii_are_subclauses_when_h_introduces_list():
    records = _records(
        [
            {"text": "1. General", "page": 1},
            {"text": "(1) Conditions", "page": 1},
            {"text": "(h) the following conditions apply:", "page": 1},
            {"text": "(i) first condition;", "page": 1},
            {"text": "(ii) second condition.", "page": 1},
        ]
    )
    citations = {row["cite"] for row in records}
    assert "1(1)(h)(i)" in citations
    assert "1(1)(h)(ii)" in citations
    assert "1(1)(i)" not in citations


def test_roman_markers_are_siblings_unless_previous_clause_introduces_list():
    records = _records(
        [
            {"text": "1. General", "page": 1},
            {"text": "(1) Details", "page": 1},
            {"text": "(i) first independent item;", "page": 1},
            {"text": "(ii) second independent item.", "page": 1},
        ]
    )
    citations = {row["cite"] for row in records}
    assert "1(1)(i)" in citations
    assert "1(1)(ii)" in citations
    assert "1(1)(i)(ii)" not in citations


def test_devanagari_clause_markers_are_supported():
    records = _records(
        [
            {"text": "1. General", "page": 1},
            {"text": "(1) लागू जानकारी:", "page": 1},
            {"text": "(क) पहला विवरण; (ख) दूसरा विवरण।", "page": 1},
        ]
    )
    citations = {row["cite"] for row in records}
    assert "1(1)(क)" in citations
    assert "1(1)(ख)" in citations


def test_schedule_is_preserved_as_schedule_not_fake_regulations():
    records = _records(
        [
            {"text": "1. Main regulation", "page": 1},
            {"text": "SCHEDULE I - Nutritional claims", "page": 2},
            {"text": "1. Energy not more than 40 kcal", "page": 2},
            {"text": "2. Fat not more than 3 g", "page": 2},
        ]
    )
    schedules = [row for row in records if row["level"] == "schedule"]
    rules = [row for row in records if row["level"] == "rule"]
    assert len(schedules) == 1
    assert "Energy" in schedules[0]["text"]
    assert "Fat" in schedules[0]["text"]
    assert [row["cite"] for row in rules] == ["1"]


def test_parent_page_ranges_include_child_pages():
    records = _records(
        [
            {"text": "1. General", "page": 1},
            {"text": "(1) Requirement", "page": 2},
            {"text": "(a) detail", "page": 3},
        ]
    )
    by_cite = {row["cite"]: row for row in records}
    assert by_cite["1"]["page_end"] == 3
    assert by_cite["1(1)"]["page_end"] == 3


def test_invalid_noise_threshold_is_rejected():
    for value in (0, -0.1, 1.1):
        try:
            strip_noise([], min_share=value)
        except ValueError:
            pass
        else:
            raise AssertionError(f"Expected ValueError for min_share={value}")


def test_proviso_updates_parent_page_range_without_extending_leaf_clause():
    records = _records(
        [
            {"text": "1. Labelling", "page": 1},
            {"text": "(1) A package shall contain:", "page": 1},
            {"text": "(a) the name", "page": 1},
            {"text": "Provided that an exception applies.", "page": 2},
        ]
    )
    by_cite = {row["cite"]: row for row in records}
    assert by_cite["1(1)"]["page_end"] == 2
    assert by_cite["1(1)(a)"]["page_end"] == 1


def test_hindi_schedule_heading_is_kept_as_schedule():
    records = _records(
        [
            {"text": "1. Main regulation", "page": 1},
            {"text": "अनुसूची I - पोषण संबंधी दावे", "page": 2},
            {"text": "1. ऊर्जा 40 किलो कैलोरी से अधिक नहीं", "page": 2},
        ]
    )
    schedules = [row for row in records if row["level"] == "schedule"]
    rules = [row for row in records if row["level"] == "rule"]
    assert len(schedules) == 1
    assert "ऊर्जा" in schedules[0]["text"]
    assert [row["cite"] for row in rules] == ["1"]
