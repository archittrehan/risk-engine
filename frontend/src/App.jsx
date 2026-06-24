import { Routes, Route, NavLink } from 'react-router-dom'
import ReviewQueue from './pages/ReviewQueue.jsx'
import OrderDetail from './pages/OrderDetail.jsx'
import Simulator from './pages/Simulator.jsx'
import AllOrders from './pages/AllOrders.jsx'
import Analytics from './pages/Analytics.jsx'

export default function App() {
  const today = new Date().toLocaleDateString('en-IN', {
    weekday: 'long', day: '2-digit', month: 'long', year: 'numeric'
  })

  return (
    <>
      <header className="masthead">
        <div className="masthead__brand">
          <div className="masthead__title">
            The Risk <em>Ledger</em>
          </div>
          <div className="masthead__sub">Reviewer Console · Detective's Toolkit</div>
        </div>
        <nav className="masthead__nav">
          <NavLink to="/" end className={({isActive}) => `nav-link ${isActive ? 'nav-link--active' : ''}`}>Queue</NavLink>
          <NavLink to="/all" className={({isActive}) => `nav-link ${isActive ? 'nav-link--active' : ''}`}>Audit Log</NavLink>
          <NavLink to="/analytics" className={({isActive}) => `nav-link ${isActive ? 'nav-link--active' : ''}`}>Analytics</NavLink>
          <NavLink to="/simulate" className={({isActive}) => `nav-link ${isActive ? 'nav-link--active' : ''}`}>Simulator</NavLink>
          <span className="masthead__date">{today}</span>
        </nav>
      </header>
      <main className="main">
        <Routes>
          <Route path="/" element={<ReviewQueue />} />
          <Route path="/all" element={<AllOrders />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/order/:id" element={<OrderDetail />} />
          <Route path="/simulate" element={<Simulator />} />
        </Routes>
      </main>
    </>
  )
}
