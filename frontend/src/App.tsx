import { Route, Routes } from 'react-router'

import { AppLayout } from './components/layout/AppLayout'
import { LanguageProvider } from './i18n/LanguageProvider'
import { isDocumentUploadEnabled } from './lib/features'
import { AskPage } from './pages/AskPage'
import { DocumentsPage } from './pages/DocumentsPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { SearchPage } from './pages/SearchPage'

export default function App() {
  return (
    <LanguageProvider>
      <Routes>
        <Route element={<AppLayout />}>
          <Route index element={<AskPage />} />
          <Route path="search" element={<SearchPage />} />
          {/* Hidden unless VITE_ENABLE_DOCUMENT_UPLOAD is "true": /documents is then "Page not found". */}
          {isDocumentUploadEnabled() && <Route path="documents" element={<DocumentsPage />} />}
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </LanguageProvider>
  )
}
