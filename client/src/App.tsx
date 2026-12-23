import { BrowserRouter, Link, Route, Routes } from 'react-router';

import { LoginPage } from './features/auth/LoginPage';
import { LogoutButton } from './features/auth/LogoutButton';
import { useAuthSession } from './features/auth/use-auth-session';
import { LocationsPage } from './features/locations/LocationsPage';
import { AdminAuthorRequestsPage } from './features/users/AdminAuthorRequestsPage';
import { AdminUsersPage } from './features/users/AdminUsersPage';
import { ProfilePage } from './features/users/ProfilePage';
import { RegisterPage } from './features/users/RegisterPage';

import './app.css';

function AppLayout() {
  const session = useAuthSession();

  return (
    <div className="app-shell">
      <header className="app-header">
        <nav className="app-nav" aria-label="Glavna navigacija">
          <Link className="brand" to="/">
            CTC
          </Link>

          <div className="nav-links">
            <Link to="/">Početna</Link>

            {session === null ? (
              <>
                <Link to="/login">Prijava</Link>
                <Link to="/register">Registracija</Link>
              </>
            ) : (
              <>
                <Link to="/locations">Lokacije</Link>
                <Link to="/profile">Profil</Link>
                <LogoutButton />
              </>
            )}
          </div>
        </nav>
      </header>

      <main className="app-main">
        <Routes>
          <Route
            path="/"
            element={
              <section className="home-card">
                <h1>CTC</h1>
                <p className="home-subtitle">Catch Trade Connect</p>

                <p>Platforma za razmenu ribolovnih lokacija i ulova.</p>

                {session === null ? (
                  <>
                    <Link className="primary-button" to="/login">
                      Prijavi se
                    </Link>
                    <Link className="primary-button" to="/register">
                      Registruj se
                    </Link>
                  </>
                ) : (
                  <p className="auth-success" role="status">
                    Uspešno ste prijavljeni.
                  </p>
                )}
              </section>
            }
          />

          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/locations/:id?" element={session ? <LocationsPage /> : <LoginPage />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="/admin/users" element={<AdminUsersPage />} />
          <Route path="/admin/author-requests" element={<AdminAuthorRequestsPage />} />

          <Route
            path="*"
            element={
              <section className="home-card">
                <h1>Stranica nije pronađena</h1>

                <Link className="primary-button" to="/">
                  Nazad na početnu
                </Link>
              </section>
            }
          />
        </Routes>
      </main>
    </div>
  );
}

export function App() {
  return (
    <BrowserRouter>
      <AppLayout />
    </BrowserRouter>
  );
}
