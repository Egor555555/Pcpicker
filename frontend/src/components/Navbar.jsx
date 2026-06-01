import React from 'react';
import { Link, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../App';
import '../styles/Navbar.css';

export default function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const initials = user?.full_name
    ? user.full_name.split(' ').map((n) => n[0]).join('').toUpperCase().slice(0, 2)
    : '?';

  const handleLogout = () => {
    logout();
    navigate('/');
  };

  const isActive = (path) => location.pathname === path ? 'active' : '';

  return (
    <nav className="navbar">
      <div className="navbar-container">
        <Link to="/" className="navbar-logo">
          <div className="nl-box">PC</div>
          <span className="nl-text">PCPicker</span>
        </Link>
        <div className="navbar-links">
          <Link to="/" className={isActive('/')}>Подбор ПК</Link>
          {user && <Link to="/profile" className={isActive('/profile')}>Мои сборки</Link>}
          {user ? (
            <div className="nav-user">
              <div className="avatar">{initials}</div>
              <span className="avatar-name">{user.full_name.split(' ')[0]}</span>
              <button className="btn-logout" onClick={handleLogout}>Выйти</button>
            </div>
          ) : (
            <Link to="/login" className="btn-login">Войти</Link>
          )}
        </div>
      </div>
    </nav>
  );
}
