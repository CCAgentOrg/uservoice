import { StrictMode } from 'react'
import { HashRouter, Routes, Route, Navigate } from 'react-router-dom'
import { createRoot } from 'react-dom/client'
import './index.css'
import Lists from './pages/Lists'
import Dashboard from './pages/Dashboard'
import Reviews from './pages/Reviews'

// HashRouter: the built site is static and may be served from a sub-path
// (e.g. GitHub Pages), where BrowserRouter deep links would 404.
//
// Routing model: apps + reviews are per LIST. A list (dashboard in
// dashboards.json) owns its data file and its two views:
//   /lists                 instance landing — one card per list
//   /<listId>/dashboard    that list's app directory
//   /<listId>/reviews      that list's review rotator
// Legacy /dashboard, /reviews (+ ?list=<id>) keep working for old links
// and single-list deploys without a manifest.
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <HashRouter>
      <Routes>
        <Route path="/" element={<Navigate to="/lists" replace />} />
        <Route path="/lists" element={<Lists />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/reviews" element={<Reviews />} />
        <Route path="/:listId/dashboard" element={<Dashboard />} />
        <Route path="/:listId/reviews" element={<Reviews />} />
      </Routes>
    </HashRouter>
  </StrictMode>,
)
