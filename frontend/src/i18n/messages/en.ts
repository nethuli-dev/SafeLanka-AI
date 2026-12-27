/**
 * English interface text: the complete reference dictionary. Its shape defines
 * the Messages type, so every key used in the app must exist here, and the
 * Sinhala and Tamil dictionaries must have exactly the same keys.
 *
 * Text with numbers or names is a function, so each language can put them in
 * its own word order. Never put identifiers, citations ([n]) or file names
 * inside translations: they are passed in as values.
 */
const plural = (count: number, one: string, many: string) => (count === 1 ? one : many)

export const en = {
  common: {
    cancel: 'Cancel',
    newTab: 'opens in a new tab',
    /** Browser tab title for a page. */
    pageTitle: (page: string) => `${page} · SafeLanka AI`,
    charactersUsed: (length: number, max: number) => `${length} / ${max} characters`,
    charactersOver: (over: number, max: number) =>
      `${over} ${plural(over, 'character', 'characters')} over the ${max}-character limit`,
  },

  layout: {
    skipToContent: 'Skip to main content',
    homeLink: 'SafeLanka AI home',
    mainNavigation: 'Main',
    openMenu: 'Open menu',
    closeMenu: 'Close menu',
    tagline: 'An AI-powered Disaster Preparedness & Emergency Knowledge Assistant for Sri Lanka',
    nav: {
      home: 'Home',
      ask: 'Ask SafeLanka AI',
      search: 'Knowledge Library',
      documents: 'Documents',
      guide: 'Preparedness Guide',
      about: 'About the Project',
    },
  },

  languageSelector: {
    label: 'Language',
  },

  theme: {
    label: 'Theme',
    light: 'Light',
    dark: 'Dark',
    system: 'System',
  },

  footer: {
    notReplacement: 'SafeLanka AI supports preparedness; it does not replace official emergency alerts.',
    followOfficial: 'In an emergency, follow instructions from the Disaster Management Centre and your local authorities.',
    aiGenerated:
      'Answers are AI-generated using available knowledge-base information. The knowledge base is intended to contain trusted disaster-preparedness resources.',
  },

  serverStatus: {
    checking: 'Checking server…',
    online: 'Server online',
    offline: 'Server unavailable',
    unreachable: 'The SafeLanka AI server cannot be reached right now.',
    reachableAgain: 'The SafeLanka AI server can be reached again.',
  },

  emergency: {
    title: 'In an emergency',
    body: 'Follow instructions from the Disaster Management Centre and your local authorities. SafeLanka AI does not issue live alerts.',
  },

  /** Shown on the Ask page, in every language, before a question is sent. */
  privacy: {
    title: 'Before you ask: how your question is used',
    sentToGoogle:
      'Your question is sent to Google Gemini, an AI service from Google, to generate an answer. Relevant excerpts from the documents may be sent with it.',
    googleUse:
      'Under Google’s terms for the unpaid Gemini API, Google may use what is sent, and the answers, to improve its services. Human reviewers may also read them.',
    doNotShare:
      'Do not include passwords, personal identification details (such as national identity card or passport numbers), confidential information or other sensitive personal information.',
    translations:
      'The Sinhala and Tamil versions of this website were translated with machine assistance and still need review by native speakers.',
  },

  /** Shown only when Sinhala or Tamil is selected. */
  translationNotice: {
    title: 'About Sinhala and Tamil',
    interface:
      'This page was translated with the help of machine translation and has not yet been reviewed by native speakers.',
    answers:
      'AI answers in this language may be produced from English-language source documents. They have not been reviewed by native-speaking disaster-safety specialists. If anything is unclear, follow official instructions.',
  },

  /** Notices about the language of an answer and of the document search (Ask page). */
  answerLanguage: {
    /** Each language's name, written in this interface language. */
    names: { en: 'English', si: 'Sinhala', ta: 'Tamil' },
    englishAnswerTitle: 'This answer is in English',
    englishAnswerBody: (requested: string) =>
      `You asked for an answer in ${requested}, but this answer was written in English.`,
    searchedWithOriginalTitle: 'Searched with your original question',
    searchedWithOriginalBody:
      'Translating your question for the document search was not available, so the documents were searched using your question as written. The results may be less complete.',
    requestedIn: (requested: string, current: string) =>
      `This answer was requested in ${requested}. To get an answer in ${current}, ask the question again.`,
  },

  /** Example questions by hazard (Ask page). Examples only: nothing is monitored. */
  topics: {
    heading: 'Start from a topic',
    intro:
      'Choose a topic to put an example question in the box. You can edit it before asking. These are examples only: SafeLanka AI does not monitor conditions or issue warnings.',
    floods: { title: 'Floods', question: 'How should I prepare my home and family for a flood?' },
    landslides: { title: 'Landslides', question: 'What are the warning signs of a landslide?' },
    lightning: { title: 'Lightning and thunderstorms', question: 'How can I stay safe during a thunderstorm with lightning?' },
    tsunami: { title: 'Tsunami', question: 'What should I do if a tsunami warning is issued for my area?' },
    heat: { title: 'Extreme heat', question: 'How can I protect my family during extreme heat?' },
    general: { title: 'General preparedness', question: 'What should a household emergency kit contain?' },
  },

  ask: {
    pageTitle: 'Ask a question',
    heading: 'Ask a preparedness question',
    description:
      'Ask about floods, landslides, thunderstorms and tsunamis. Answers are AI-generated using available knowledge-base information, and show the sources they used.',
    questionLabel: 'Your question',
    questionHint: 'English, Sinhala or Tamil. For example: “What should I do when a flood warning is issued?”',
    placeholder: 'Type your question here',
    submit: 'Ask',
    submitting: 'Asking…',
    emptyError: 'Please enter a question.',
    tooLongError: (max: number) => `Please shorten your question to ${max} characters or fewer.`,
    answerHeading: 'Answer',
    howHeading: 'How answers work',
    how1: 'Relevant passages are retrieved from the knowledge base, which is intended to contain trusted disaster-preparedness resources.',
    how2: 'The answer uses only those passages and cites them as [1], [2] …',
    how3: 'Each citation is checked against the sources actually used.',
    how4: 'If the documents do not cover your question, you will be told so instead of given a guess.',
    /** The three steps of "How answers work"; the step texts reuse how1–how4. */
    step1Title: 'Ask a disaster-preparedness question',
    step1Body: 'Type it in English, Sinhala or Tamil, or start from a topic.',
    step2Title: 'SafeLanka AI searches its knowledge base',
    step3Title: 'Get an answer with source citations',
  },

  answer: {
    idle: 'Your answer and the sources it is based on will appear here.',
    loadingTitle: 'Searching the knowledge base and preparing an answer…',
    loadingBody:
      'The time this takes can vary. The first question after the server restarts can take longer while the search model loads.',
    cancelledTitle: 'Request cancelled',
    cancelledBody: 'Your question is still in the box above, so you can ask it again when you are ready.',
    errorTitle: 'Your question could not be answered',
    errorKept: 'Your question has been kept, so you can try again.',
    yourQuestion: 'Your question',
    aiHeading: 'AI-generated answer',
    intro: 'Written by AI from the document passages listed under Sources. Check them before you rely on it.',
    safetyHeading: 'Important safety information',
    cautionTitle: 'Check this answer carefully',
    empty: 'The answer was empty.',
    disclaimer:
      'AI-generated using available knowledge-base information. It is not an official warning or instruction. In an emergency, follow the Disaster Management Centre and your local authorities.',
    notAnswered: 'SafeLanka AI did not provide an answer to this question.',
    urgentInformation:
      'For urgent safety information, follow official announcements from the Disaster Management Centre and your local authorities.',
    statusTitles: {
      no_documents: 'The knowledge base has no documents yet',
      no_relevant_evidence: 'No relevant information found',
      evidence_too_large: 'Please narrow your question',
      insufficient_evidence: 'Not enough information to answer',
      unknown: 'No answer available',
    },
    /**
     * The backend's fixed messages for each status (backend qa_service
     * QA_MESSAGES). English shows the backend's own text; other languages show
     * these translations of it.
     */
    statusMessages: {
      no_documents: 'No documents are available in the knowledge base yet.',
      no_relevant_evidence: 'No relevant information was found in the available documents.',
      evidence_too_large:
        'Relevant information was found but could not be prepared for answering. Please try a more specific question.',
      insufficient_evidence:
        'The available documents do not contain enough information to answer this question reliably.',
    },
    cautions: {
      partially_valid:
        'Some of the source references in this answer do not match the document passages it was given, so parts of it could not be checked.',
      invalid:
        'None of the source references in this answer match the document passages it was given, so it could not be checked against them.',
      missing:
        'This answer does not reference the document passages it was given, so it could not be checked against them.',
      unavailable:
        'The citation check result is not available, so this answer could not be checked against its sources.',
    },
    announce: {
      loading: 'Searching for an answer. This can take a moment.',
      cancelled: 'Request cancelled. Your question is still in the question box.',
      ready: 'Answer ready. It is shown in the Answer section.',
      readyWithCaution: 'Answer ready, with a caution: check this answer carefully.',
      notAnswered: (title: string, message: string) => `No answer given: ${title}. ${message}`,
    },
  },

  sources: {
    heading: 'Sources',
    headingWithCount: (count: number) => `Sources (${count})`,
    none: 'No source details were returned for this answer, so it cannot be checked against the documents.',
    intro: 'The AI was given these passages from the uploaded documents.',
    linkHint: 'Select a reference such as [1] in the answer to go to its source.',
    checkLabel: 'Citation check: ',
    check: {
      valid: 'All references in the answer match a source below',
      partially_valid: 'Some references in the answer do not match any source below',
      invalid: 'No reference in the answer matches a source below',
      missing: 'The answer does not refer to any source below',
      unavailable: 'The citation check result is not available',
    },
    unmatchedLabel: 'Unmatched references: ',
    andMore: (count: number) => ` and ${count} more`,
    checkDisclaimer:
      'A matching reference shows which passage a statement is based on. It does not prove that the answer is correct or complete.',
    cited: 'Cited in answer',
    notCited: 'Not cited',
    citedState: 'cited in answer',
    notCitedState: 'not cited',
    sourceName: (sourceId: number, filename: string) => `Source ${sourceId}: ${filename}`,
    sourceNameWithPage: (sourceId: number, filename: string, page: number) =>
      `Source ${sourceId}: ${filename}, page ${page}`,
    page: (page: number) => `Page ${page}`,
    skipped: (count: number) =>
      count === 1
        ? '1 source could not be shown because its details were incomplete.'
        : `${count} sources could not be shown because their details were incomplete.`,
    origin: {
      sri_lanka: 'Published in Sri Lanka',
      international: 'International reference, not Sri Lankan guidance',
    },
    internationalTitle: 'This answer uses international guidance',
    internationalBody:
      'Some of it comes from documents published outside Sri Lanka. It is not official Sri Lankan advice, and services it mentions may not exist here. Follow Sri Lankan authorities first.',
  },

  search: {
    pageTitle: 'Search documents',
    heading: 'Search the documents',
    description:
      "Find passages in the knowledge base. Search shows the documents' own text; it does not write an answer.",
    queryLabel: 'Search terms',
    queryHint: 'Words or a short phrase, for example “flood evacuation” or “landslide warning signs”.',
    placeholder: 'Type here',
    resultCountLabel: 'Number of results',
    submit: 'Search',
    submitting: 'Searching…',
    emptyError: 'Please enter something to search for.',
    tooLongError: (max: number) => `Please shorten your search to ${max} characters or fewer.`,
    resultsHeading: 'Results',
    howHeading: 'How search works',
    how1: 'Search finds passages in the knowledge base that are closest to your wording. The knowledge base is intended to contain trusted disaster-preparedness resources.',
    how2: 'Results are numbered from the closest match. A higher place does not mean a passage is more accurate or up to date.',
    how3BeforeLink: 'Search shows the documents’ own words. For a written answer with its sources, ',
    how3Link: 'ask a question',
    how3AfterLink: '.',
  },

  searchResults: {
    passages: (count: number) => (count === 1 ? '1 matching passage' : `${count} matching passages`),
    summaryBeforeCount: (_query: string) => '',
    summaryAfterCount: (query: string) => ` for “${query}”, best match first.`,
    idle: 'Matching passages from the uploaded documents will appear here.',
    loadingTitle: 'Searching the uploaded documents…',
    loadingBody: 'The first search after the server restarts can take longer while the search model loads.',
    cancelledTitle: 'Search cancelled',
    cancelledBody: 'Your search terms are still in the box above, so you can search again when you are ready.',
    errorTitle: 'The search could not be completed',
    errorKept: 'Your search terms have been kept, so you can try again.',
    noDocumentsTitle: 'The knowledge base has no documents yet',
    noDocumentsBody: 'There is nothing to search until documents have been added.',
    addDocuments: 'Add documents',
    unshowableTitle: 'Results could not be shown',
    unshowableBody: 'The matching passages were returned without their text, so they cannot be displayed.',
    noneTitle: 'No matching passages found',
    noneBody: 'No passages in the uploaded documents match your search. Try different or fewer words.',
    skipped: (count: number) =>
      count === 1
        ? '1 result could not be shown because its text was missing.'
        : `${count} results could not be shown because their text was missing.`,
    unknownDocument: 'Document name not available',
    resultName: (rank: number, documentName: string) => `Result ${rank}: ${documentName}`,
    page: (page: number) => `Page ${page}`,
    showFull: 'Show full passage',
    showLess: 'Show less',
    toggleName: (expanded: boolean, rank: number) => `${expanded ? 'Show less' : 'Show full passage'}, result ${rank}`,
    announce: {
      loading: 'Searching the knowledge base.',
      cancelled: 'Search cancelled. Your search terms are still in the search box.',
      found: (count: number) => `${count === 1 ? '1 matching passage' : `${count} matching passages`} found.`,
      noDocuments: 'No results: the knowledge base has no documents yet.',
      none: 'No matching passages found.',
    },
  },

  documents: {
    pageTitle: 'Add documents',
    heading: 'Add documents',
    description:
      'Add PDF documents to the knowledge base so their content can be searched and used to answer questions. Only add documents from trusted disaster-preparedness sources.',
    localOnlyTitle: 'For local development only',
    localOnlyBody:
      'Uploading is not protected by sign-in yet: anyone who can reach the server can add documents. Keep this page turned off on any public site until sign-in and permissions are added.',
    uploadHeading: 'Upload a PDF',
    rule1: (maxPages: number) => `PDF files only, up to 15 MB and ${maxPages} pages.`,
    rule2: 'The PDF must contain selectable text. Scanned PDFs are not supported yet.',
    rule3: 'Password-protected PDFs are not supported.',
    rule4: 'A PDF that is already in the knowledge base is rejected as a duplicate.',
    chooseLabel: 'Choose a PDF',
    dropHint: 'or drag and drop a PDF here',
    selected: (name: string, size: string) => `Selected: ${name} (${size})`,
    submit: 'Upload',
    submitting: 'Uploading…',
    statusHeading: 'Upload status',
    noFile: 'Choose a PDF to upload first.',
    oneFile: 'Drop one PDF at a time.',
    alreadyAdded: 'This file has been added. Choose another PDF to upload.',
  },

  uploadValidation: {
    notPdf: 'Only PDF files can be uploaded. Choose a file ending in .pdf.',
    empty: 'This file is empty. Choose a PDF that contains text.',
    justOverLimit: 'This file is just over the 15 MB limit. Choose a smaller PDF.',
    overLimit: (size: string) => `This file is ${size}, which is over the 15 MB limit. Choose a smaller PDF.`,
    bytes: (count: number) => `${count} ${count === 1 ? 'byte' : 'bytes'}`,
  },

  uploadStatus: {
    idle: 'Upload progress and the result will appear here.',
    uploading: (name: string) => `Uploading ${name}`,
    sending: 'Sending the file…',
    percentSent: (percent: number) => `${percent}% sent`,
    processingTitle: 'Processing the document',
    processingBody:
      'The file was sent. The server is now reading the text, splitting it into sections and storing them for search. Large documents can take a few minutes. The server does not report progress for this step.',
    cancelledTitle: 'Upload cancelled',
    cancelledBody: 'Your file is still selected, so you can upload it again when you are ready.',
    errorTitle: 'The document could not be added',
    errorUnconfirmedTitle: 'Could not confirm that the document was added',
    errorKept: 'Your file is still selected, so you can try again.',
    timeout:
      'The upload took longer than 5 minutes, so the app stopped waiting. The server may still have finished adding the document. Before trying again, search for a phrase from it: if it was added, uploading it again will be rejected as a duplicate.',
    processingInterrupted:
      'The file had already been sent, so the server may still have added the document. Search for a phrase from it before trying again.',
    successTitle: 'Document added to the knowledge base',
    file: 'File',
    pages: 'Pages',
    sectionsCreated: 'Text sections created',
    sectionsStored: 'Sections stored for search',
    nextBefore: 'You can now ',
    nextSearch: 'search the documents',
    nextBetween: ' or ',
    nextAsk: 'ask a question',
    nextAfter: '.',
    announce: {
      uploading: (name: string) => `Uploading ${name}.`,
      processing: 'Upload complete. The server is processing the document.',
      cancelled: 'Upload cancelled.',
      success: (pages: string, sections: string) => `Document added: ${pages}, ${sections}.`,
      pages: (count: number, formatted: string) => `${formatted} ${count === 1 ? 'page' : 'pages'}`,
      sections: (count: number, formatted: string) => `${formatted} ${count === 1 ? 'text section' : 'text sections'}`,
    },
  },

  /** Safe messages for failed requests (api/errors.ts chooses which). */
  errors: {
    network: 'Cannot reach the SafeLanka AI server. Check your connection and try again.',
    timeout: 'The server took too long to respond. Please try again.',
    cancelled: 'The request was cancelled.',
    validation: 'Please check your input and try again.',
    unexpected: 'Something went wrong. Please try again.',
    aiFailed: 'The AI service could not complete the request. Please try again.',
    aiUnavailable: 'The AI service is temporarily unavailable. Please try again later.',
    aiTimeout: 'The AI service took too long to respond. Please try again.',
    knowledgeBaseUnavailable: 'The knowledge base is temporarily unavailable. Please try again later.',
    rateLimited: 'Too many requests right now. Please wait a moment and try again.',
    serverError: 'The server ran into a problem. Please try again.',
    /** HTTP 200 with a body that is empty or not the expected shape. */
    invalidResponse: 'The server sent a reply that could not be read. Please try again.',
    /** A request error from the server whose text has no translation (non-English only). */
    requestRejected: 'The server could not accept this request. Please check it and try again.',
  },

  /**
   * Translations of the backend's fixed upload errors (backend
   * app/api/documents.py and pdf_service.py). English shows the backend's own text.
   */
  serverMessages: {
    onlyPdf: 'Only PDF files are supported.',
    tooLarge: 'PDF file is too large. Maximum size is 15 MB.',
    invalidPdf: 'The uploaded file is not a valid PDF.',
    duplicate: 'Duplicate document: this PDF has already been uploaded.',
    passwordProtected: 'Password-protected PDFs are not supported.',
    tooManyPages: (maxPages: number) => `PDF exceeds the maximum of ${maxPages} pages.`,
    unreadable: 'Unable to read this PDF document.',
    noSelectableText: 'No selectable text was found. This may be a scanned PDF. OCR support will be added later.',
    noUsableText: 'No usable text chunks could be created.',
  },

  home: {
    pageTitle: 'Home',
    heading: 'Be prepared. Stay informed.',
    description: 'Your AI-powered disaster preparedness and emergency knowledge assistant for Sri Lanka.',
    askButton: 'Ask a question',
    libraryButton: 'Browse the Knowledge Library',
    sourcesNote:
      'Answers are generated by AI from the documents in the knowledge base, and each one lists the sources it used. If the documents do not cover your question, you are told so.',
    topicsHeading: 'Start with a common question',
    topicsIntro: 'Choose one to open it in the question box. You can change it before you ask.',
    cards: {
      floods: {
        title: 'Flood preparedness',
        text: 'What causes floods, and planning for before, during and after one.',
      },
      landslides: {
        title: 'Landslide safety',
        text: 'Warning signs in the ground and buildings, and how early warnings work.',
      },
      lightning: {
        title: 'Lightning and thunderstorms',
        text: 'Finding shelter, and what to avoid touching or using during a storm.',
      },
      tsunami: {
        title: 'Tsunami preparedness',
        text: 'Natural warning signs, evacuation routes and moving to high ground.',
      },
    },
    prepareHeading: 'Prepare before an emergency',
    prepareIntro: 'Start with what the documents say about supplies, planning and local hazards.',
    prepare: {
      kit: {
        title: 'Household emergency kit',
        text: 'Open an example question about what a kit should contain.',
      },
      plan: {
        title: 'Family emergency plan',
        text: 'See where the documents cover family communication and a place to meet.',
      },
      guide: {
        title: 'Disaster preparedness resources',
        text: 'See what each document covers, and on which page.',
      },
      library: {
        title: 'Knowledge Library',
        text: 'Search the documents, or open the original PDFs.',
      },
    },
    /** Descriptions of the photographs, for people who cannot see them. */
    photos: {
      hero: 'Grassy ridge above misty green mountains at Ella Gap, Sri Lanka',
      floods: 'Muddy, rain-swollen river between trees in Sri Lanka during the monsoon',
      landslides: 'Steep green hillside with exposed rock and low cloud near Ella, Sri Lanka',
      lightning: 'Branched lightning bolt striking beyond dark water at night',
      tsunami: 'Waves reaching the palm-lined beach at Mirissa, Sri Lanka',
      kit: 'Open red first aid bag filled with supplies',
      plan: 'Hands holding a pen over an open notebook on a desk',
    },
    photoCredits: 'Photo credits',
    photoNote:
      'The photos illustrate each topic and do not show current conditions. All have been cropped and resized. The lightning photo was taken in the United States.',
    howHeading: 'How it works',
    how1: 'Ask in English, Sinhala or Tamil.',
    how2: 'SafeLanka AI finds the most relevant passages in its documents.',
    how3: 'AI writes an answer from those passages, with numbered references you can check.',
    aboutLink: 'More about how answers are made',
    guideLink: 'See what the documents cover',
  },

  library: {
    heading: 'Documents prepared for this project',
    intro:
      'These four public documents were chosen for the local demonstration. This page cannot tell which documents are loaded on the server you are using, so search to see what it contains.',
    addDocument: 'Add a document',
    topic: 'Topic',
    origin: 'Origin',
    year: 'Year',
    length: 'Length',
    language: 'Language',
    english: 'English',
    openOriginal: 'Open the original PDF',
    pages: (count: number) => (count === 1 ? '1 page' : `${count} pages`),
  },

  guide: {
    pageTitle: 'Preparedness Guide',
    heading: 'Find guidance by hazard',
    description:
      'See what each document covers and on which page, then open the original or ask a question about it.',
    limitsTitle: 'Check where the guidance comes from',
    limitsBody:
      'Only the landslide document was published in Sri Lanka. The others come from the United States: some alerts, services and insurance schemes they mention do not exist here. Follow Sri Lankan authorities first.',
    topicsNavigation: 'Guide topics',
    coversHeading: 'What the documents cover',
    askAbout: 'Ask about this',
    generalNote: 'No document is only about general preparedness. These parts of the other documents cover it.',
    pages: (from: number, to: number) => (from === to ? `Page ${from}` : `Pages ${from}–${to}`),
    topics: {
      floods: {
        overview: 'What causes floods, and the main ways to protect yourself',
        before: 'Before a flood: knowing your risk, alerts, an evacuation plan and supplies',
        during: 'During a flood: when to leave, reaching higher ground and staying out of floodwater',
        after: 'After a flood: returning home, drinking water, electrical hazards and cleaning up',
      },
      landslides: {
        areas: 'The districts expected to be at risk during the 2021 southwest monsoon',
        warnings: 'How NBRO issues landslide early warnings, and how to request a site inspection',
        signs: 'Warning signs in the ground, buildings, trees and springs',
        before: 'Before the rainy season: drains, ground cracks and unstable slopes near your home',
        during: 'During intense rain: staying alert and keeping away from unstable slopes',
        danger: 'If you suspect immediate danger: who to tell, and when it is safe to return',
      },
      lightning: {
        overview: 'Finding shelter when a thunderstorm warning is issued',
        before: 'Before a storm: sturdy shelter, trees near your home and surge protection',
        during: 'During a storm: staying indoors, and what to avoid touching or using',
        after: 'After a storm: checking forecasts, and fallen power lines and trees',
      },
      tsunami: {
        overview: 'What a tsunami is, and its natural warning signs',
        before: 'Before a tsunami: local risk, evacuation routes and a family plan',
        during: 'During a tsunami: earthquakes, moving to high ground and what to do in a boat',
        after: 'After a tsunami: areas to avoid, floodwater and electrical hazards',
      },
      general: {
        supplies: 'Emergency supplies, medicines, important documents and an evacuation plan',
        contact: 'A family communication plan and a place to meet',
      },
    },
  },

  about: {
    pageTitle: 'About the Project',
    heading: 'How SafeLanka AI works',
    description:
      'A portfolio project that shows how AI can make disaster-preparedness documents easier to use. It is not an official service.',
    whyHeading: 'Why it was built',
    why1:
      'Preparedness advice is often spread across long PDF documents. SafeLanka AI lets people ask a question in their own words and see which document and page the answer came from.',
    why2: 'It is meant for learning and preparing before an emergency, not for use during one.',
    howHeading: 'How an answer is made',
    howIntro:
      'The method is called retrieval-augmented generation (RAG): the AI is given passages from the documents and told to answer only from them.',
    how1:
      'Each PDF is split into short passages, and each passage is stored with a numerical description of its meaning.',
    how2:
      'Your question is described in the same way and compared with the stored passages to find the closest ones.',
    how3: 'Those passages and your question are sent to Google Gemini, which writes the answer.',
    how4: 'Each reference in the answer is checked against the passages that were sent.',
    citationsHeading: 'Sources and citations',
    citations1:
      'Numbers such as [1] in an answer link to the document and page they refer to. A reference that matches no source is pointed out.',
    citations2:
      'A matching reference shows where a statement came from. It does not prove that the statement is correct, so read the original for anything important.',
    languagesHeading: 'Languages',
    languages1:
      'The documents are in English. Questions can be asked in English, Sinhala or Tamil, but Sinhala and Tamil questions may find less relevant passages.',
    languages2:
      'The Sinhala and Tamil text on this website is machine-assisted, and answers in those languages are written by AI. Neither has been independently reviewed.',
    technologyHeading: 'Technology',
    technology: {
      frontend: 'Website',
      backend: 'Server',
      search: 'Document search',
      ai: 'AI model',
    },
    limitsHeading: 'Limits',
    limit1: 'It does not monitor weather, rivers or hazards, and it does not issue warnings.',
    limit2:
      'It knows only the documents in its knowledge base. The demonstration set has four documents, three of them from the United States.',
    limit3: 'AI answers can be wrong or incomplete, even when their references match.',
    limit4: 'Scanned PDFs cannot be read.',
    limit5: 'There are no user accounts, so adding documents is turned off by default.',
  },

  notFound: {
    pageTitle: 'Page not found',
    heading: 'Page not found',
    body: 'The page you are looking for does not exist or has moved.',
    back: 'Go to Home',
  },
}
