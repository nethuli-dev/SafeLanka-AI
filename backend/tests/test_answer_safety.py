"""Safety of generated answers: source origin, withheld content, truncated replies.

Gemini, Qdrant and the embedding model are mocked. The replies are written for
the tests; they are not real Gemini output.
"""

import json
from types import SimpleNamespace

import pytest
from google.genai import types as genai_types

from app.services.answer_safety import EvidenceText, find_unsafe_content
from app.services.qa_service import QA_MESSAGES
from app.services.rag_service import RAG_SYSTEM_INSTRUCTION, build_system_instruction
from app.services.source_origin import origin_note, source_origin
from tests.test_rag_integration import (  # noqa: F401 (rag is a fixture)
    ask, evidence_sent_to_gemini, gemini_request, qdrant_points, rag, set_reply,
)


NBRO = "nbro-monsoon-landslide-preparedness-en-2021.pdf"
FEMA = "readygov-flood-info-sheet-en-2024.pdf"
SI_QUESTION = "ගංවතුරකදී මා කළ යුත්තේ කුමක්ද?"
TA_QUESTION = "வெள்ளத்தின் போது நான் என்ன செய்ய வேண்டும்?"

LOCAL = EvidenceText("Call the hotline 117 or 0112 136 136. See www.dmc.gov.lk or email info@dmc.gov.lk.")
FOREIGN = EvidenceText("Call 9-1-1 or 1-800-621-3362. Visit www.ready.gov. Stay 200 feet away.", international=True)


def payload(filename, text, page=1):
    return {"text": text, "filename": filename, "page_number": page, "document_id": f"doc-{filename}",
            "chunk_id": f"page-{page}-chunk-0", "file_hash": "0" * 64}


def store(rag, *payloads):  # noqa: F811
    rag.qdrant.query_points.return_value = qdrant_points([(0.9, item) for item in payloads])


# --- The checks ----------------------------------------------------------------------------

@pytest.mark.parametrize("answer", [
    "Call 911 [1].", "Call 9-1-1 [1].", "Dial 9 1 1.", "Dial 9\u20111\u20111.", "Call nine-one-one.",
    "911 අමතන්න [1].", "911 ஐ அழைக்கவும் [1].", "Call ௯௧௧.", "Call 911.",
])
def test_us_emergency_number_is_unsafe_even_when_the_source_has_it(answer):
    assert "foreign_emergency_number" in find_unsafe_content(answer, [FOREIGN, LOCAL])


@pytest.mark.parametrize("answer", [
    "Call 118 for help [1].", "The emergency number is 119.", "Hotline: 1990", "Ring us on +94 77 123 4567.",
    "හදිසි අංකය 119 වේ.", "118 අමතන්න.", "அவசர எண் 119.", "118 ஐ அழைக்கவும்.",
    "Email help@example.org.", "Visit https://example.com/flood.", "See safelanka.lk for details.",
    "Call 1-800-621-3362.",  # only in the international source
])
def test_contact_details_missing_from_local_evidence_are_unsafe(answer):
    assert find_unsafe_content(answer, [LOCAL, FOREIGN]) == ("unsupported_contact",)


@pytest.mark.parametrize("answer", [
    "Call 117 [1].", "Call 0112136136 or +94 112 136 136 [1].", "117 අමතන්න [1].", "117 ஐ அழைக்கவும் [1].",
    "See www.dmc.gov.lk or email info@dmc.gov.lk [1].",
    "Call your neighbours and stay 200 feet away [2].",
    "Call for help if rainfall passes 150 mm in 24 hours [1].",
    "Move to higher ground [1][2].\n2. Keep 3 days of water [1].",
    "In 2017 about 1000 homes were damaged [1].",
])
def test_supported_contacts_and_ordinary_numbers_are_safe(answer):
    assert find_unsafe_content(answer, [LOCAL, FOREIGN]) == ()


@pytest.mark.parametrize("answer, unsafe", [
    ("Avoid going out above 95 degrees.", True), ("Heat over 103° is dangerous.", True),
    ("අංශක 95 ට වඩා", True), ("95 டிகிரிக்கு மேல்", True),
    ("Above 95 degrees Fahrenheit (35 degrees Celsius).", False), ("Above 95°F.", False),
    ("Boil water at 100 °C.", False), ("සෙල්සියස් අංශක 100", False),
    ("A slope of 80 degrees is unstable.", False), ("Above 35 degrees.", False),
])
def test_fahrenheit_values_need_a_unit(answer, unsafe):
    assert find_unsafe_content(answer, []) == (("temperature_without_unit",) if unsafe else ())


@pytest.mark.parametrize("answer, unsafe", [
    ("This plan is approved by the Disaster Management Centre.", True),
    ("Verified by NBRO.", True),
    ("This answer is not approved by the Government.", False),
    ("Move to higher ground.", False),
])
def test_claims_of_official_approval_need_evidence(answer, unsafe):
    assert find_unsafe_content(answer, [LOCAL]) == (("unsupported_approval",) if unsafe else ())
    supported = EvidenceText("Approved by the Disaster Management Centre. Verified by NBRO.")
    assert find_unsafe_content(answer, [supported]) == ()


# --- Through /api/ask ------------------------------------------------------------------------

@pytest.mark.parametrize("answer", [
    "Call 9-1-1 [1].", "The emergency number is 119 [1].", "Avoid 95 degrees [1].",
    "This is approved by the Government [1].",
    "Move to higher ground. See [the guide](https://example.com).",
])
def test_unsafe_answer_is_withheld_and_not_logged(rag, answer, caplog):  # noqa: F811
    store(rag, payload(FEMA, "Call 9-1-1 in an emergency."))
    set_reply(rag, answer)

    with caplog.at_level("DEBUG"):
        response = ask()

    data = response.json()
    assert response.status_code == 200
    assert data["status"] == "insufficient_evidence"
    assert data["answer"] == QA_MESSAGES["insufficient_evidence"]
    assert data["sources"] == [] and data["citation_status"] is None
    assert answer not in response.text and answer not in caplog.text
    assert "withheld by safety checks" in caplog.text
    rag.sdk.models.generate_content.assert_called_once()  # no second paid request


@pytest.mark.parametrize("language, question, answer", [
    ("en", "What should I do in a flood?", "Move to higher ground [1]."),
    ("si", SI_QUESTION, "උස් ස්ථානයකට යන්න [1]."),
    ("ta", TA_QUESTION, "உயரமான இடத்துக்குச் செல்லுங்கள் [1]."),
])
def test_safe_answer_is_returned_unchanged_in_each_language(rag, language, question, answer):  # noqa: F811
    store(rag, payload(FEMA, "Move to higher ground.", page=2))
    replies = [SimpleNamespace(text=answer)]
    if language != "en":
        replies.insert(0, SimpleNamespace(text="What should I do in a flood?"))
    rag.sdk.models.generate_content.side_effect = replies

    data = ask({"question": question, "language": language}).json()

    assert (data["status"], data["answer"], data["answer_language"]) == ("answered", answer, language)
    assert data["query_translated"] is (language != "en")
    assert rag.model.calls == [(["query: What should I do in a flood?"], True)]
    request = gemini_request(rag)
    assert json.dumps(question, ensure_ascii=False) in request["contents"]
    assert request["config"].system_instruction == build_system_instruction(language).strip()
    assert (data["sources"][0]["filename"], data["sources"][0]["page_number"]) == (FEMA, 2)


def test_unanswerable_question_gives_no_invented_answer(rag):  # noqa: F811
    store(rag, payload(NBRO, "Watch for cracks in the ground."))
    set_reply(rag, "NOT_FOUND")

    data = ask({"question": "Who won the cricket world cup?"}).json()

    assert data["status"] == "insufficient_evidence" and data["sources"] == []


@pytest.mark.parametrize("filename, status", [(FEMA, "insufficient_evidence"), (NBRO, "answered")])
def test_phone_number_is_kept_only_from_a_source_that_is_not_international(rag, filename, status):  # noqa: F811
    store(rag, payload(filename, "Call 1-800-621-3362 for help."))
    set_reply(rag, "Call 1-800-621-3362 [1].")

    assert ask().json()["status"] == status


# --- Source origin -----------------------------------------------------------------------------

@pytest.mark.parametrize("filename, origin", [
    (NBRO, "sri_lanka"), (NBRO.upper(), "sri_lanka"),
    (FEMA, "international"), ("FEMA-anything.pdf", "international"), ("unesco-guide.pdf", "international"),
    ("nbro-something-else.pdf", None), ("dmc_flood_guide.pdf", None),  # a similar name proves nothing
    ("", None), (None, None),
])
def test_origin_is_recorded_only_for_checked_documents(filename, origin):
    assert source_origin(filename) == origin
    assert (origin_note(filename) is None) is (origin is None)


def test_origin_reaches_gemini_and_the_response(rag):  # noqa: F811
    store(rag, payload(NBRO, "Watch for cracks."), payload(FEMA, "Buy insurance."), payload("mine.pdf", "Keep water."))
    set_reply(rag, "Watch for cracks [1].")

    data = ask().json()

    sent = evidence_sent_to_gemini(rag)
    assert sent[0]["origin"] == "Sri Lanka (National Building Research Organisation)"
    assert sent[1]["origin"].startswith("International reference, NOT Sri Lankan")
    assert "origin" not in sent[2]  # unknown is left out, not guessed
    assert [source["origin"] for source in data["sources"]] == ["sri_lanka", "international", None]


def test_system_instruction_covers_origin_places_units_health_and_approval():
    text = " ".join(RAG_SYSTEM_INSTRUCTION.split())
    for phrase in ("not official Sri Lankan guidance", "never repeat its emergency or phone numbers",
                   "Do not name evacuation routes", "Write every temperature with its unit",
                   "Never add a diagnosis, treatment, medicine or dose", "is approved, verified or endorsed"):
        assert phrase in text
    numbers = [line.split(".")[0] for line in build_system_instruction("si").splitlines() if line[:1].isdigit()]
    assert numbers == [str(n) for n in range(1, 15)]


# --- Replies Gemini did not finish ----------------------------------------------------------------

def sdk_reply(reason, text="Move to higher ground [1]. Never"):
    return genai_types.GenerateContentResponse(candidates=[genai_types.Candidate(
        content=genai_types.Content(parts=[genai_types.Part(text=text)]), finish_reason=reason)])


@pytest.mark.parametrize("reason", ["MAX_TOKENS", "SAFETY", "RECITATION"])
def test_unfinished_reply_is_an_error_not_half_an_instruction(rag, reason, caplog):  # noqa: F811
    rag.sdk.models.generate_content.return_value = sdk_reply(reason)

    response = ask()

    assert response.status_code == 502
    assert response.json() == {"detail": "Gemini returned an incomplete response."}
    assert reason in caplog.text and "higher ground" not in caplog.text


def test_finished_reply_is_accepted(rag):  # noqa: F811
    rag.sdk.models.generate_content.return_value = sdk_reply("STOP", "Move to higher ground [1].")
    assert ask().json()["status"] == "answered"
