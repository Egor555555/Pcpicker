import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../App';
import { api } from '../services/api';
import '../styles/ProfilePage.css';

export default function ProfilePage() {
  const { user } = useAuth();
  const [builds, setBuilds] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedBuild, setSelectedBuild] = useState(null);
  const [deleteConfirm, setDeleteConfirm] = useState(null);

  useEffect(() => {
    loadBuilds();
  }, []);

  const loadBuilds = async () => {
    try {
      const data = await api.builds.list();
      setBuilds(data);
    } catch (err) {
      console.error('Failed to load builds:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await api.builds.delete(id);
      setBuilds((prev) => prev.filter((b) => b.id !== id));
      setDeleteConfirm(null);
      if (selectedBuild?.id === id) setSelectedBuild(null);
    } catch (err) {
      alert('Ошибка при удалении: ' + err.message);
    }
  };

  const handleView = async (build) => {
    try {
      const detail = await api.builds.get(build.id);
      setSelectedBuild(detail);
    } catch (err) {
      alert('Ошибка при загрузке сборки: ' + err.message);
    }
  };

  const initials = user?.full_name
    ? user.full_name.split(' ').map((n) => n[0]).join('').toUpperCase().slice(0, 2)
    : '?';

  return (
    <div className="profile-page">
      <div className="container">
        <div className="profile-layout">
          <aside className="profile-sidebar">
            <div className="profile-avatar">
              <div className="avatar-large">{initials}</div>
            </div>
            <div className="profile-info">
              <h3 className="profile-name">{user?.full_name || 'Пользователь'}</h3>
              <p className="profile-email">{user?.email || ''}</p>
              <div className="profile-stats">
                <span className="stat-label">Сборок:</span>
                <span className="stat-value">{builds.length}</span>
              </div>
            </div>
          </aside>

          <main className="profile-content">
            <h2>Мои сборки</h2>

            {loading ? (
              <div className="loading">Загрузка...</div>
            ) : builds.length === 0 ? (
              <div className="empty-state">
                <p>У вас пока нет сохранённых сборок.</p>
                <Link to="/" className="btn-primary">Подобрать конфигурацию</Link>
              </div>
            ) : (
              <div className="builds-grid">
                {builds.map((build) => (
                  <div key={build.id} className="build-card">
                    <div className="build-header">
                      <h3>{build.name}</h3>
                      <span className="build-date">
                        {new Date(build.created_at).toLocaleDateString('ru-RU')}
                      </span>
                    </div>
                    <div className="build-tags">
                      {build.component_tags.slice(0, 4).map((tag, i) => (
                        <span key={i} className="build-tag">{tag}</span>
                      ))}
                      {build.component_tags.length > 4 && (
                        <span className="build-tag more">+{build.component_tags.length - 4}</span>
                      )}
                    </div>
                    <div className="build-footer">
                      <span className="build-price">{build.total_price.toLocaleString('ru-RU')} ₽</span>
                      <div className="build-actions">
                        <button className="btn-view" onClick={() => handleView(build)}>
                          Просмотр
                        </button>
                        <button className="btn-delete" onClick={() => setDeleteConfirm(build)}>
                          Удалить
                        </button>
                      </div>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </main>
        </div>
      </div>

      {selectedBuild && (
        <div className="modal-overlay" onClick={() => setSelectedBuild(null)}>
          <div className="modal build-detail-modal" onClick={(e) => e.stopPropagation()}>
            <h3>{selectedBuild.name}</h3>
            {selectedBuild.description && <p className="build-description">{selectedBuild.description}</p>}
            <div className="build-detail-items">
              {selectedBuild.items && selectedBuild.items.map((item, i) => (
                <div key={i} className="detail-item">
                  <span className="detail-category">{item.category}:</span>{' '}
                  <span className="detail-name">{item.component.name}</span>
                  <span className="detail-price">
                    {item.component.best_price.toLocaleString('ru-RU')} ₽
                  </span>
                  {item.component.product_url && (
                    <a href={item.component.product_url} target="_blank" rel="noopener noreferrer" className="detail-buy">
                      Купить →
                    </a>
                  )}
                </div>
              ))}
            </div>
            <div className="build-detail-total">
              Итого: {selectedBuild.total_price.toLocaleString('ru-RU')} ₽
            </div>
            <button className="btn-secondary btn-full" onClick={() => setSelectedBuild(null)}>Закрыть</button>
          </div>
        </div>
      )}

      {deleteConfirm && (
        <div className="modal-overlay" onClick={() => setDeleteConfirm(null)}>
          <div className="modal delete-modal" onClick={(e) => e.stopPropagation()}>
            <h3>Удалить сборку?</h3>
            <p>Вы уверены, что хотите удалить «{deleteConfirm.name}»? Это действие нельзя отменить.</p>
            <div className="modal-actions">
              <button className="btn-secondary" onClick={() => setDeleteConfirm(null)}>Отмена</button>
              <button className="btn-danger" onClick={() => handleDelete(deleteConfirm.id)}>Удалить</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
