import { StrictMode } from 'react'
import { HashRouter, Routes, Route } from 'react-router-dom'
import { createRoot } from 'react-dom/client'
import './index.css'
import Lists from './pages/Lists'
import InstanceDashboard from './pages/InstanceDashboard'
import Dashboard from './pages/Dashboard'
import ReviewsList from './pages/ReviewsList'
import Reviews from './pages/Reviews'
import Search from './pages/Search'

// HashRouter: the built site is static and may be served from a sub-path
// (e.g. GitHub Pages), where BrowserRouter deep links would 404.
//
// Routing model: apps + reviews are per LIST. A list (dashboard in
// dashboards.json) owns its data file and its views:
//   /lists                 instance landing — one card per list
//   /<listId>/dashboard    that list's apps + summaries
//   /<listId>/reviews      that list's reviews LIST page
//   /<listId>/watch        that list's TV rotator (Watch)
// Legacy /dashboard, /reviews-list, /reviews(=Watch), /watch and
// ?list=<id> / ?app=<appId> filters keep working for old links and
// single-list deploys without a manifest.
createRoot(document.getElementById('root')).render(
  <StrictMode>
    <HashRouter>
      <Routes>
        <Route path="/" element={<InstanceDashboard />} />
        <Route path="/lists" element={<Lists />} />
        <Route path="/search" element={<Search />} />
        <Route path="/dashboard" element={<Dashboard />} />
        <Route path="/reviews-list" element={<ReviewsList />} />
        <Route path="/reviews" element={<Reviews />} />
        <Route path="/watch" element={<Reviews />} />
        <Route path="/:listId/dashboard" element={<Dashboard />} />
        <Route path="/:listId/reviews" element={<ReviewsList />} />
        <Route path="/:listId/watch" element={<Reviews />} />
      </Routes>
    </HashRouter>
  </StrictMode>,
)
