# SafeLanka AI – interface translation review

**Status: the Sinhala and Tamil translations are machine-assisted drafts. They have not been reviewed by native speakers or by disaster-safety specialists, and they are not officially approved or verified by anyone.**

This document lists what needs review before the translations can be relied on. It covers the website's own text (buttons, headings, notices, error messages). It does not cover AI answers, which are generated at request time (see “AI answers” below).

## Languages

| Language | Code | Dictionary | Status |
| --- | --- | --- | --- |
| English | `en` | `frontend/src/i18n/messages/en.ts` | Reference text. Every key starts here. |
| Sinhala | `si` | `frontend/src/i18n/messages/si.ts` | **Draft, needs native-speaker review.** Complete: every English key has a Sinhala text. |
| Tamil | `ta` | `frontend/src/i18n/messages/ta.ts` | **Draft, needs native-speaker review.** Complete: every English key has a Tamil text. Written for Sri Lankan Tamil usage. |

While Sinhala or Tamil is selected, every page except “Page not found” shows a notice saying the page was machine-translated and not yet reviewed by native speakers. The Ask page and every AI answer add that answers in that language may be produced from English-language documents and have not been reviewed by native-speaking disaster-safety specialists. **Keep these notices until a review is complete.**

## How to review

1. Open `si.ts` or `ta.ts`. Each key matches the English key in `en.ts` (same position, same name).
2. Compare meaning, not just words. A translation must not add, remove, soften or strengthen any instruction.
3. Values written as functions (for example ``(count) => `${count} …` ``) insert numbers, file names or the user's search. Keep the `${…}` parts; word order may change.
4. Do not translate: `SafeLanka AI`, citations such as `[1]`, file names, `PDF`, `MB`, `KB`, `OCR`.
5. After a change, run `npm test` in `frontend/`. The tests check that every key exists in all three languages, that inserted values survive, and that the emergency notices still name the Disaster Management Centre.
6. Record the reviewer, date and scope below, then update this status table. Do not mark a language as reviewed until the safety terms below have been checked.

## Disaster-safety terminology needing native-speaker review

These terms carry safety meaning. Each needs confirmation against the wording used by the Disaster Management Centre (DMC) and local authorities.

| English | Sinhala draft | Tamil draft | Notes for the reviewer |
| --- | --- | --- | --- |
| Disaster Management Centre | ආපදා කළමනාකරණ මධ්‍යස්ථානය | அனர்த்த முகாமைத்துவ நிலையம் | Intended to be the centre's official names. Confirm them against DMC publications. |
| local authorities | ප්‍රාදේශීය බලධාරීන් | உள்ளூர் அதிகாரிகள் | Check whether a more common phrase is used locally, for example for Divisional Secretariat or Grama Niladhari level. |
| In an emergency | හදිසි අවස්ථාවක | அவசர நிலையில் | |
| official emergency alerts | නිල හදිසි අනතුරු ඇඟවීම් | உத்தியோகபூர்வ அவசர எச்சரிக்கைகள் | Must read as government alerts, which this app does not issue. |
| live alerts | සජීවී අනතුරු ඇඟවීම් | நேரடி எச்சரிக்கைகள் | Means real-time warnings. Check that it is not read as “live broadcast”. |
| warning (official warning, flood warning) | අනතුරු ඇඟවීම | எச்சரிக்கை | |
| not an official warning or instruction | නිල අනතුරු ඇඟවීමක් හෝ නිල උපදෙසක් නොවේ | உத்தியோகபூர்வ எச்சரிக்கையோ அறிவுறுத்தலோ அல்ல | **Critical.** The negation must stay clear. |
| preparedness | ආපදා සූදානම | அனர்த்த முன்னாயத்தம் | |
| hazards / disasters | ආපදා | அனர்த்தங்கள் | |
| flood | ගංවතුර | வெள்ளம் | |
| landslide | නායයෑම් | மண்சரிவு | |
| cyclone | සුළි කුණාටු | சூறாவளி | |
| evacuation (in the search example) | ඉවත් වීම | வெளியேற்றம் | Check whether “ඉවත් කිරීම” or another term is the official one. |
| landslide warning signs (search example) | නායයෑම් අනතුරු ලකුණු | மண்சரிவு எச்சரிக்கை அறிகுறிகள் | |
| knowledge base | දැනුම් පදනම | அறிவுத் தளம் | Technical term; a plainer phrase may be clearer. |
| source / citation (reference) | මූලාශ්‍රය / යොමුව | மூலம் / மேற்கோள் | Used consistently across the citation-check messages. |
| AI-generated | AI මගින් ජනනය කළ | AI மூலம் உருவாக்கப்பட்ட | “AI” is kept in Latin letters. Check whether a local-language explanation is needed. |

**Not present in the interface text:** step-by-step safety instructions for floods, landslides, lightning and thunderstorms, or tsunamis, and medical or public-health advice. The interface gives no safety procedures of its own. Those come only from the documents, through AI answers with citations. No new safety advice was added in translation.

## Strings that remain uncertain

- **Sinhala:** `charactersOver` (“අකුරු 1000 සීමාව අකුරු 5කින් ඉක්මවා ඇත”) is an awkward construction. The count suffix “…ක්” is attached to numerals (for example `${count}ක්`); check that it reads naturally.
- **Sinhala:** `nextBefore` / `nextSearch` / `nextBetween` / `nextAsk` / `nextAfter` build one sentence (“ඔබට දැන් ලේඛනවල සෙවිය හෝ ප්‍රශ්නයක් ඇසිය හැක.”) with links in the middle. Confirm the verb forms.
- **Sinhala and Tamil:** “sign-in” is translated as ගිණුම් පිවිසුම / கணக்கு உள்நுழைவு. This is only on the Documents page, which is off by default.
- **Sinhala and Tamil:** `server` is translated as සේවාදායකය / சேவையகம. Users may know the English word better.
- **Tamil:** imperative forms vary between polite (கேளுங்கள், தேடுங்கள்) and plain (தேடு, பதிவேற்று) for short buttons. Choose one register.
- **Tamil:** `common.cancel` is “இரத்துசெய்”. Check this is the expected Sri Lankan form (compare “ரத்துசெய்”).
- **Both:** the language names in the hint (“English, Sinhala or Tamil”) and the example questions should be checked for natural phrasing.
- **Both, privacy notice:** all of `privacy` (shown above the Ask button). **Important.** Check that it says plainly that questions go to Google Gemini, that Google may use them and that people may read them, and that “do not include” is a clear negative instruction. It must not promise privacy or confidentiality.
- **Both, source origin:** `sources.origin`, `sources.internationalTitle` and `sources.internationalBody` (on source cards and below an answer). **Important.** Check that they say plainly that the guidance is not Sri Lankan, and that they do not suggest any document is officially approved.
- **Both, added later:** the answer-language notices (`answerLanguage`: “this answer is in English”, “searched with your original question”, “requested in …”); and the product description (`layout.tagline`, in the Ask banner and the footer). Also the hazard topics (`topics`: six titles, six example questions and the intro saying nothing is monitored), the three steps of “How answers work” (`ask.step*`) and `errors.invalidResponse`. Check the hazard names against the terms used by the Disaster Management Centre and the Department of Meteorology, in particular “Lightning and thunderstorms” (අකුණු සහ ගිගුරුම් සහිත කුණාටු / மின்னல் மற்றும் இடியுடன் கூடிய மழை) and “Extreme heat” (අධික උණුසුම / கடும் வெப்பம்).
- **Both, added 27 December 2026:** `search.placeholder` (shortened to “Type here” so that it fits narrow phones) and `uploadStatus.errorUnconfirmedTitle` (“Could not confirm that the document was added”; it must not say that the upload failed or succeeded).
- **Both, redesign text:** the Home, Knowledge Library, Preparedness Guide and About pages (`home`, `library`, `guide`, `about`), the menu names (`layout.nav`), the theme names (`theme`), and `answer.intro` and `answer.safetyHeading`. **Important:** `guide.limitsBody` (only the landslide document is Sri Lankan; services in the others may not exist here), `guide.topics` (short descriptions of what each document covers, not instructions) and `about.languages2` (the text and answers have not been independently reviewed).

## What is not translated, by design

- **The user's own question, search terms and file names.** They are shown exactly as entered.
- **AI answers.** They are generated by the backend from the uploaded documents and shown exactly as received, with their `[n]` citations. The selected interface language is sent as the requested answer language. The model may still answer in English, and the page then says so.
- **Search results.** These are the documents' own text, which is usually English.
- **Backend messages.** The backend sends fixed English texts. Sinhala and Tamil pages show a translation only when the text is exactly one the frontend knows (`frontend/src/i18n/serverText.ts`). A changed or unknown message is shown as sent for answer statuses, or replaced by a general translated message for request errors. It is never replaced by a translation that might say something different.
- **The browser's own controls**, such as the file picker's “Choose File” button. They follow the browser's language, not the app's.
- **The page description in `frontend/index.html`.** This is static HTML read before the app starts, so it stays in English.

## AI answers in Sinhala and Tamil

AI answers in Sinhala or Tamil may be produced from English-language source documents. The backend instructs the model not to describe its answers as official, verified or reviewed translations. No answer has been reviewed by native-speaking disaster-safety specialists, and the interface says so whenever Sinhala or Tamil is selected.

## Review log

| Date | Language | Reviewer (name and role) | Scope | Result |
| --- | --- | --- | --- | --- |
| – | Sinhala | – | – | **Not reviewed** |
| – | Tamil | – | – | **Not reviewed** |
