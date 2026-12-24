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
      ask: 'Ask',
      search: 'Search',
      documents: 'Documents',
    },
  },

  languageSelector: {
    label: 'Language',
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
      'Ask about floods, landslides, cyclones and other hazards in Sri Lanka. Answers are AI-generated using available knowledge-base information, and show the sources they used.',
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
      'This usually takes a few seconds. The first question after the server restarts can take longer while the search model loads.',
    cancelledTitle: 'Request cancelled',
    cancelledBody: 'Your question is still in the box above, so you can ask it again when you are ready.',
    errorTitle: 'Your question could not be answered',
    errorKept: 'Your question has been kept, so you can try again.',
    yourQuestion: 'Your question',
    aiHeading: 'AI-generated answer',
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
  },

  search: {
    pageTitle: 'Search documents',
    heading: 'Search the documents',
    description:
      "Find passages in the knowledge base. Search shows the documents' own text; it does not write an answer.",
    queryLabel: 'Search terms',
    queryHint: 'Words or a short phrase, for example “flood evacuation” or “landslide warning signs”.',
    placeholder: 'Type what you are looking for',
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

  notFound: {
    pageTitle: 'Page not found',
    heading: 'Page not found',
    body: 'The page you are looking for does not exist or has moved.',
    back: 'Back to Ask',
  },
}
