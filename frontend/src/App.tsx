import { Route, Routes, useLocation } from 'react-router'

import { AppLayout } from './components/layout/AppLayout'
import { LanguageProvider } from './i18n/LanguageProvider'
import { isDocumentUploadEnabled } from './lib/features'
import { topicFromState } from './lib/topics'
import { AboutPage } from './pages/AboutPage'
import { AskPage } from './pages/AskPage'
import { DocumentsPage } from './pages/DocumentsPage'
import { GuidePage } from './pages/GuidePage'
import { HomePage } from './pages/HomePage'
import { NotFoundPage } from './pages/NotFoundPage'
import { SearchPage } from './pages/SearchPage'
import { ThemeProvider } from './theme/ThemeProvider'

/** The Ask page, starting with the example of a topic chosen on another page (nothing is sent). */
function AskRoute() {
  return <AskPage initialTopic={topicFromState(useLocation().state)} />
}

export default function App() {
  return (
    <ThemeProvider>
      <LanguageProvider>
        <Routes>
          <Route element={<AppLayout />}>
            <Route index element={<HomePage />} />
            <Route path="ask" element={<AskRoute />} />
            <Route path="search" element={<SearchPage />} />
            {/* Hidden unless VITE_ENABLE_DOCUMENT_UPLOAD is "true": /documents is then "Page not found". */}
            {isDocumentUploadEnabled() && <Route path="documents" element={<DocumentsPage />} />}
            <Route path="guide" element={<GuidePage />} />
            <Route path="about" element={<AboutPage />} />
            <Route path="*" element={<NotFoundPage />} />
          </Route>
        </Routes>
      </LanguageProvider>
    </ThemeProvider>
  )
}
