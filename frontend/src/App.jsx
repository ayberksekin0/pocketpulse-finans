import { lazy } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import Layout from './components/Layout';
import { Spinner } from './components/ui';
import { useAuth } from './context/AuthContext';
import Login from './pages/Login';
import Register from './pages/Register';

// Sayfalar ihtiyaç anında yüklenir (ilk açılış daha hızlı)
const Accounts = lazy(() => import('./pages/Accounts'));
const Admin = lazy(() => import('./pages/Admin'));
const Alerts = lazy(() => import('./pages/Alerts'));
const Budgets = lazy(() => import('./pages/Budgets'));
const Categories = lazy(() => import('./pages/Categories'));
const Dashboard = lazy(() => import('./pages/Dashboard'));
const Goals = lazy(() => import('./pages/Goals'));
const Investments = lazy(() => import('./pages/Investments'));
const Market = lazy(() => import('./pages/Market'));
const NotFound = lazy(() => import('./pages/NotFound'));
const Profile = lazy(() => import('./pages/Profile'));
const Reports = lazy(() => import('./pages/Reports'));
const Transactions = lazy(() => import('./pages/Transactions'));

function RequireAuth({ children }) {
  const { user, checking } = useAuth();
  const location = useLocation();
  if (checking) return <Spinner label="Oturum kontrol ediliyor…" />;
  if (!user) return <Navigate to="/giris" replace state={{ from: location.pathname }} />;
  return children;
}

function RequireAdmin({ children }) {
  const { isAdmin } = useAuth();
  return isAdmin ? children : <Navigate to="/" replace />;
}

function GuestOnly({ children }) {
  const { user, checking } = useAuth();
  if (checking) return <Spinner />;
  return user ? <Navigate to="/" replace /> : children;
}

export default function App() {
  return (
    <Routes>
      <Route path="/giris" element={<GuestOnly><Login /></GuestOnly>} />
      <Route path="/kayit" element={<GuestOnly><Register /></GuestOnly>} />
      <Route element={<RequireAuth><Layout /></RequireAuth>}>
        <Route index element={<Dashboard />} />
        <Route path="hesaplar" element={<Accounts />} />
        <Route path="islemler" element={<Transactions />} />
        <Route path="butceler" element={<Budgets />} />
        <Route path="hedefler" element={<Goals />} />
        <Route path="yatirimlar" element={<Investments />} />
        <Route path="piyasa" element={<Market />} />
        <Route path="raporlar" element={<Reports />} />
        <Route path="alarmlar" element={<Alerts />} />
        <Route path="kategoriler" element={<Categories />} />
        <Route path="profil" element={<Profile />} />
        <Route path="yonetim" element={<RequireAdmin><Admin /></RequireAdmin>} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  );
}
