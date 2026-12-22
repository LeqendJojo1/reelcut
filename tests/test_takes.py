import json
import os

from reelcut.captions import chunk_words, to_ass, to_srt
from reelcut.plan import clips_from_plan, dump_plan
from reelcut.takes import Phrase, best_takes, build_clips, split_phrases, trim_fillers
from reelcut.transcript import Word, load_words, parse_words

HERE = os.path.dirname(__file__)
SAMPLE = os.path.join(HERE, "..", "examples", "sample_scribe.json")


def W(t, s, e):
    return Word(t, s, e)


def test_load_scribe_skips_spacing():
    words = load_words(SAMPLE)
    assert words[0].text == "Hallo"
    assert all(w.text.strip() for w in words)
    assert len(words) == 15


def test_load_whisper():
    data = {"segments": [{"words": [{"word": " Hi", "start": 0, "end": 0.3}, {"word": " there", "start": 0.3, "end": 0.6}]}]}
    assert [w.text for w in parse_words(data)] == ["Hi", "there"]


def test_unknown_format():
    import pytest
    with pytest.raises(ValueError):
        parse_words({"foo": 1})


def test_split_by_gap():
    ph = split_phrases([W("a", 0, 0.2), W("b", 0.3, 0.5), W("c", 2.0, 2.2)], gap=0.7)
    assert [p.text for p in ph] == ["a b", "c"]


def test_trim_fillers():
    p = trim_fillers(Phrase([W("ähm", 0, 0.2), W("Hallo", 0.3, 0.5), W("äh", 0.6, 0.7)]))
    assert p.text == "Hallo"
    assert trim_fillers(Phrase([W("äh", 0, 0.1)])) is None
    p = trim_fillers(Phrase([W("Um", 0, 0.2), W("acht", 0.3, 0.5)]))  # a real word in German
    assert p.text == "Um acht"


def test_keeps_last_take_and_drops_broken():
    takes = best_takes(split_phrases(load_words(SAMPLE), 0.7))
    texts = [t.text for t in takes]
    assert texts == ["Hallo ich bin Tom", "Ich backe Brot seit zwanzig Jahren."]
    assert takes[0].start == 2.2  # the second, complete take


def test_distinct_lines_are_all_kept():
    ph = [Phrase([W("Erster", 0, 0.3), W("Satz", 0.3, 0.6)]), Phrase([W("ganz", 2, 2.3), W("anderes", 2.3, 2.8)])]
    assert len(best_takes(ph)) == 2


def test_build_clips_no_overlap_and_timeline():
    ph = [Phrase([W("a", 1.0, 1.5), W("b", 1.5, 2.0)]), Phrase([W("c", 2.1, 2.5), W("d", 2.5, 3.0)])]
    clips = build_clips(ph, pad=(0.15, 0.25))
    assert clips[0].src_start == 0.85
    assert clips[1].src_start >= clips[0].src_end  # padding must not overlap
    assert abs(clips[1].out_start - clips[0].duration) < 1e-9


def test_captions_follow_output_timeline():
    takes = best_takes(split_phrases(load_words(SAMPLE), 0.7))
    clips = build_clips(takes)
    chunks = chunk_words(clips)
    first = chunks[0][0]
    assert first[0] == "Hallo" and abs(first[1] - 0.15) < 1e-6  # shifted from 2.2s to just after the pad
    for ch in chunks:
        assert len(ch) <= 3
    srt = to_srt(clips)
    assert srt.startswith("1\n00:00:00,150 --> ")
    ass = to_ass(clips)
    assert "Dialogue:" in ass and "HALLO" in ass


def test_plan_roundtrip(tmp_path):
    takes = best_takes(split_phrases(load_words(SAMPLE), 0.7))
    path = tmp_path / "plan.json"
    dump_plan(takes, str(path), video="in.mp4")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["takes"] = data["takes"][1:]  # user deletes the first take
    path.write_text(json.dumps(data), encoding="utf-8")
    video, clips = clips_from_plan(str(path))
    assert video == "in.mp4" and len(clips) == 1
    assert clips[0].phrase.text.startswith("Ich backe")


def test_false_start_is_replaced_by_full_line():
    from reelcut.takes import is_repeat
    assert is_repeat("Sag mal was.", "Sag mal was, bei dem jemand widerspricht.")
    assert not is_repeat("Ich backe Brot.", "Mein Laden ist in Potsdam.")


def test_sentence_said_twice_in_one_breath():
    from reelcut.takes import dedupe_sentences
    p = Phrase([W("Ein", 0, .1), W("Haus.", .1, .3), W("Ein", .5, .6), W("Haus.", .6, .8), W("Ende.", .9, 1)])
    assert dedupe_sentences(p).text == "Ein Haus. Ende."
