import { StrictMode } from 'react'
import { HashRouter, Routes, Route, Navigate } from 'react-router-dom'
import { createRoot } from 'react-dom/client'
import './index.css'
import Dashboard from './pages/Dashboard'
import Reviews from './pages/Reviews'

// HashRouter: the built site is static and may be served from a sub-path
// (e.g. GitHub Pages), where BrowserRouter deep links would 404.
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <HashRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/reviews" element={<Reviews />} />
      </Routes>
    </HashRouter>
  </StrictMode>,
)
