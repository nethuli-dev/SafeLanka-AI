import inspect
import random

import pytest

from app.services.chunking_service import create_chunks
from app.services.text_cleaner import clean_text


def test_chunking_preserves_page_numbers():

    pages = [
        {
            "page_number": 3,
            "text": "Flood preparedness information. " * 60
        }
    ]

    chunks = create_chunks(
        pages,
        chunk_size=200,
        overlap=30
    )

    assert len(chunks) > 1

    for chunk in chunks:
        assert chunk["page_number"] == 3
        assert len(chunk["text"]) > 0


def test_empty_page_is_skipped():

    pages = [
        {
            "page_number": 1,
            "text": ""
        }
    ]

    chunks = create_chunks(pages)

    assert chunks == []


# --- Chunk boundaries -----------------------------------------------------------

# An invented story about toys: not safety advice, and not from any real document.
# Its layout copies a real PDF page (each line ends with a space, and the page
# starts in the middle of a sentence). Its length and sentence lengths matter:
# the first splitter cut inside a word of the list of signs here, and repeating
# the long sentence before that list split the list in two.
INVENTED_PAGE = clean_text("""the painted sky above the toy village of Tumbledown, which exists only in this made-up
story
Nobody in Tumbledown can stop the clay hill from sliding. The toymaker can still help
the wooden villagers to be ready. This is where the “Tidy Shelf” rule from the previous
chapter, comes in handy. A villager who spots trouble early has more time to act. The
toymaker therefore painted the signs of a landslide on the model, as listed below.
Split lines: The toymaker also calls these gap lines or zigzag lines. Shortly before a
loose slab of clay slips off the model hill, thin split lines open along its top edge.
The toymaker has drawn one on every model that ever slid. So, for a wooden villager,
finding a split line is like hearing a small bell ring twice. The bell itself hangs in
the toy station and is polished every single Sunday by the wooden station master.
In addition, zigzag lines on the dolls' houses are a sign that the clay is moving.
They begin at the doorstep and climb the cardboard walls towards the roof. A zigzag
line made by the clay is wide at the doorstep and thin near the roof, so the villagers
can tell it from a line made by poor glue, which begins under the roof and runs
the other way (roof to doorstep) down the cardboard.

Now and then, water from the toy watering can runs into the split lines at the top of
the model, makes little tunnels, carries some clay along and at last comes out as a
brown trickle beside the toy bridge. When the clay shifts, a tunnel may close and the
usual trickle stops. The water then looks for another way and a new trickle appears
somewhere else on the model, often behind the bakery or under the felt meadow, where
the tin sheep stand in a row. The toymaker looks twice at a brown trickle and only
once at a clear trickle, because a brown trickle means that some of the clay deep
inside the model hill is slowly being washed away by the toy watering can. Besides
all that, leaning scarecrows, lamp posts or washing lines/flagpoles, wilted paper trees,
split/sunken toy roads, odd bumps or dips in the green felt, odd changes in the height
of the glass river, button wells that no longer line up, snapped drinking-straw
pipes, crooked doors and shutters could each be a warning that a landslide is on
its way to Tumbledown.
Split lines painted on the sliding model""".replace("\n", " \n"))

SINHALA = "ගංවතුරක් ඇති වූ විට උස් ස්ථානයකට යන්න. "
TAMIL = "வெள்ளம் ஏற்பட்டால் உயரமான இடத்துக்குச் செல்லுங்கள். "


def chunk(text, **options):
    return [item["text"] for item in create_chunks([{"page_number": 1, "text": text}], **options)]


def positions(text, chunks):
    """Where each chunk is in the page; also checks that no text was changed, lost or moved."""
    spans, start, covered = [], -1, 0
    for item in chunks:
        start = text.index(item, start + 1)
        assert not text[covered:start].strip(), "text between two chunks was lost"
        covered = max(covered, start + len(item))
        spans.append((start, start + len(item)))
    assert not text[covered:].strip()
    return spans


def assert_whole_words(text, chunks):
    for start, end in positions(text, chunks):
        assert start == 0 or text[start - 1].isspace()
        assert end == len(text) or text[end].isspace()


def test_list_of_warning_signs_is_one_whole_sentence_in_one_chunk():
    chunks = chunk(INVENTED_PAGE)

    assert_whole_words(INVENTED_PAGE, chunks)
    with_signs = [" ".join(item.split()) for item in chunks if "wilted paper trees" in item]
    assert with_signs
    for item in with_signs:
        assert "Besides all that, leaning scarecrows, lamp posts or washing lines/flagpoles, wilted paper trees" in item
        assert "could each be a warning that a landslide is on its way to Tumbledown." in item
    assert not any(item.startswith("ees,") for item in chunks)  # the old splitter cut "trees,"


def test_default_settings_are_the_measured_ones():
    # Chosen in docs/retrieval-evaluation-m4.md. Changing them needs a new evaluation, and new counts in the README.
    parameters = inspect.signature(create_chunks).parameters
    assert (parameters["chunk_size"].default, parameters["overlap"].default) == (625, 120)
    assert chunk(INVENTED_PAGE) == chunk(INVENTED_PAGE, chunk_size=625, overlap=120)


def test_default_chunks_reach_but_never_pass_the_limits():
    sentences = [f"Sentence {n} tells people what to do in a flood." for n in range(100, 200)]
    text = " ".join(sentences)
    chunks = chunk(text)
    spans = positions(text, chunks)

    assert max(map(len, chunks)) <= 625
    assert min(map(len, chunks[:-1])) > 625 - len(sentences[0]) - 1  # another sentence would not fit
    repeated = [end - start for (_, end), (start, _) in zip(spans, spans[1:])]
    assert all(0 < length <= 120 for length in repeated)


def test_page_chunks_start_and_end_at_sentences():
    chunks = chunk(INVENTED_PAGE)

    assert len(chunks) > 1
    assert all(item.endswith((".", ")")) for item in chunks[:-1])
    assert all(item[0].isupper() for item in chunks[1:])


def test_last_sentence_is_repeated_in_the_next_chunk():
    sentences = [f"Sentence number {n} tells people what to do in a flood." for n in range(40)]
    chunks = chunk(" ".join(sentences), chunk_size=300, overlap=80)

    for before, after in zip(chunks, chunks[1:]):
        last = before[before.rindex("Sentence"):]
        assert after.startswith(last) and after != last


def test_a_sentence_longer_than_the_overlap_is_not_repeated():
    first, second = "A" + "a " * 60 + "end.", "B" + "b " * 40 + "end."  # 125 and 85 characters
    text = f"{first} {second} {first}"

    assert chunk(text, chunk_size=220, overlap=50) == [f"{first} {second}", first]
    assert chunk(text, chunk_size=220, overlap=90) == [f"{first} {second}", f"{second} {first}"]


@pytest.mark.parametrize("text", [
    "flood # water rises quickly near rivers ",                # no punctuation
    "flood\n#\nwater\nrises\nquickly\n",                         # one word a line
    "flood \n \n  water\t\n # rises ",                          # unusual whitespace
    "site-\nspecific early-warning # systems ",                # words hyphenated over a line
    "අංක # " + SINHALA, "எண் # " + TAMIL,
], ids=["no-punctuation", "line-per-word", "whitespace", "hyphenated", "sinhala", "tamil"])
def test_awkward_text_is_never_cut_inside_a_word(text):
    # Numbered, so that every chunk occurs only once in the text.
    text = "".join(text.replace("#", str(n)) for n in range(100, 190)).strip()
    chunks = chunk(text, chunk_size=300, overlap=60)

    starts = [start for start, _ in positions(text, chunks)]
    assert len(chunks) > 1 and all(b > a for a, b in zip(starts, starts[1:]))
    assert_whole_words(text, chunks)
    assert all(75 <= len(item) <= 300 for item in chunks)
    assert not any(item.startswith("specific") or item.endswith("site-") for item in chunks)


@pytest.mark.parametrize("text", [
    "Ask Dr. Perera about it. ", "Rainfall was 150.5 mm on that day. ", "Use boats, ropes, etc. when needed. ",
    "Write to D. S. Silva about it. ",
])
def test_abbreviations_and_decimals_do_not_end_a_sentence(text):
    start = text.split()[0]
    for item in chunk((text * 60).strip(), chunk_size=200, overlap=50):
        assert item.startswith(start) and item.endswith(text.strip()[-6:])


def test_list_items_are_not_separated_from_their_number_or_bullet():
    for marker in ("• ", "1. ", "2) "):
        text = "\n".join(f"{marker}Keep drinking water and a torch ready" for _ in range(40))
        assert all(item.startswith(marker) for item in chunk(text, chunk_size=200, overlap=50))


def test_text_without_spaces_is_cut_without_separating_vowel_signs():
    chunks = chunk("කි" * 500, chunk_size=101, overlap=0)
    assert "".join(chunks) == "කි" * 500
    assert all(item.startswith("ක") and len(item) <= 101 for item in chunks)


def test_last_chunk_of_a_page_is_not_a_scrap():
    sentence = "Move to higher ground at once and stay there. "
    for count in range(18, 60):
        assert min(map(len, chunk((sentence * count).strip()))) >= 150


def test_short_page_is_kept_but_a_page_number_alone_is_not():
    pages = [{"page_number": 1, "text": "Call for help."}, {"page_number": 2, "text": " 12 "},
             {"page_number": 3, "text": "Flood."}]
    assert [(c["page_number"], c["chunk_id"], c["text"]) for c in create_chunks(pages)] == [
        (1, "page-1-chunk-0", "Call for help."), (3, "page-3-chunk-0", "Flood."),
    ]


def test_chunks_never_mix_pages():
    pages = [{"page_number": n, "text": f"Page{n} text about floods. " * 60} for n in (2, 5)]
    chunks = create_chunks(pages)
    assert [c["chunk_id"] for c in chunks] == [
        f"page-{n}-chunk-{i}" for n in (2, 5) for i in range(sum(c["page_number"] == n for c in chunks))
    ]
    for item in chunks:
        assert f"Page{item['page_number']}" in item["text"]
        assert f"Page{7 - item['page_number']}" not in item["text"]


def test_random_text_and_settings_always_finish_within_the_limits():
    # A chunk size of 1 once looped for ever when a sentence started at the current position.
    generator = random.Random(1)
    parts = ["word", "x", ".", "\n", " ", "•", "1. ", "සිංහල", "தமிழ்", "\n\n", "A.", "long" * 30, "site-\n", "? "]
    for _ in range(1500):
        text = "".join(generator.choice(parts) for _ in range(generator.randint(1, 60))).strip()
        size = generator.randint(1, 90)
        chunks = chunk(text, chunk_size=size, overlap=generator.randint(0, size - 1))
        assert all(item and len(item) <= size for item in chunks)


@pytest.mark.parametrize("options", [{"chunk_size": 0}, {"chunk_size": 10, "overlap": 10}, {"overlap": -1}])
def test_invalid_settings_are_refused(options):
    with pytest.raises(ValueError):
        chunk("Flood.", **options)
