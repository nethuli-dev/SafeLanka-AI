import { Route, Routes } from 'react-router'

import { AppLayout } from './components/layout/AppLayout'
import { AskPage } from './pages/AskPage'
import { NotFoundPage } from './pages/NotFoundPage'

export default function App() {
  return (
    <Routes>
      <Route element={<AppLayout />}>
        <Route index element={<AskPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  )
}
