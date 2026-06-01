import React, { useState } from 'react';
import { useLocation, useNavigate, Link } from 'react-router-dom';
import { useAuth } from '../App';
import { api } from '../services/api';
import '../styles/ResultsPage.css';

const CATEGORY_ICONS = {
  CPU: 'CPU',
  'CPU Cooler': 'COOL',
  Motherboard: 'MB',
  RAM: 'RAM',
  GPU: 'GPU',
  SSD: 'SSD',
  HDD: 'HDD',
  'Power Supply': 'PSU',
  Case: 'CASE',
};

const CATEGORY_NAMES = {
  CPU: 'Процессор',
  'CPU Cooler': 'Охлаждение CPU',
  Motherboard: 'Материнская плата',
  RAM: 'Оперативная память',
  GPU: 'Видеокарта',
  SSD: 'Накопитель SSD',
  HDD: 'Накопитель HDD',
  'Power Supply': 'Блок питания',
  Case: 'Корпус',
};

export default function ResultsPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const { user } = useAuth();
  const config = location.state?.config;
  const budget = location.state?.budget;

  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [showSaveModal, setShowSaveModal] = useState(false);
  const [buildName, setBuildName] = useState('');
  const [buildDesc, setBuildDesc] = useState('');

  if (!config) {
    return (
      <div className="results-page">
        <div className="container">
          <div className="no-results">
            <h2>Нет результатов</h2>
            <p>Сначала подберите конфигурацию на главной странице.</p>
            <Link to="/" className="btn-primary">К подбору</Link>
          </div>
        </div>
      </div>
    );
  }

  const handleSave = async () => {
    if (!user) return;
    setSaving(true);
    try {
      await api.builds.create({
        name: buildName || 'Моя сборка',
        description: buildDesc || null,
        components: config.components.map((c) => c.id || 0),
      });
      setSaved(true);
      setShowSaveModal(false);
    } catch (err) {
      alert('Ошибка при сохранении: ' + err.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="results-page">
      <div className="container">
        <h2>Результат подбора</h2>

        {config.compatibility_issues.length > 0 && (
          <div className="compatibility-alert">
            {config.compatibility_issues.map((issue, i) => (
              <div key={i} className={`issue ${issue.severity}`}>
                <strong>{issue.severity === 'error' ? 'Ошибка совместимости' : 'Предупреждение'}:</strong>
                {' '}{issue.message}
              </div>
            ))}
          </div>
        )}

        <div className="results-layout">
          <div className="components-list">
            {config.components.map((comp, i) => (
              <div key={i} className="component-card">
                <div className="component-icon">{CATEGORY_ICONS[comp.category] || '?'}</div>
                <div className="component-info">
                  <div className="component-category">{CATEGORY_NAMES[comp.category] || comp.category}</div>
                  <h3 className="component-name">{comp.name}</h3>
                  <div className="component-manufacturer">{comp.manufacturer}</div>
                  <div className="component-specs">
                    {comp.key_characteristics.map((c, j) => (
                      <span key={j} className="spec-tag">
                        {c.name}: {c.value}{c.unit ? ` ${c.unit}` : ''}
                      </span>
                    ))}
                  </div>
                  <div className="component-price">
                    <span className="price-value">{comp.price.toLocaleString('ru-RU')} ₽</span>
                    <span className="price-store">
                      {comp.product_url ? (
                        <a href={comp.product_url} target="_blank" rel="noopener noreferrer">
                          {comp.store} →
                        </a>
                      ) : comp.store}
                    </span>
                  </div>
                </div>
              </div>
            ))}
          </div>

          <div className="summary-card">
            <h3>Итого</h3>
            <div className="summary-price">
              {config.total_price.toLocaleString('ru-RU')} ₽
            </div>
            <div className="budget-bar">
              <div className="budget-bar-label">
                <span>Бюджет: {budget?.toLocaleString('ru-RU')} ₽</span>
                <span>{config.budget_percentage.toFixed(0)}%</span>
              </div>
              <div className="budget-bar-track">
                <div
                  className={`budget-bar-fill ${config.budget_percentage > 100 ? 'over' : ''}`}
                  style={{ width: `${Math.min(config.budget_percentage, 100)}%` }}
                />
              </div>
            </div>

            <button
              className="btn-primary btn-full"
              onClick={() => user ? setShowSaveModal(true) : navigate('/login')}
              disabled={!config.is_compatible}
            >
              {user ? 'Сохранить сборку' : 'Войдите, чтобы сохранить'}
            </button>
            <button className="btn-secondary btn-full" onClick={() => navigate('/')}>
              Изменить параметры
            </button>

            {saved && (
              <div className="save-success">
                Сборка сохранена! <Link to="/profile">Перейти в профиль</Link>
              </div>
            )}
          </div>
        </div>
      </div>

      {showSaveModal && (
        <div className="modal-overlay" onClick={() => setShowSaveModal(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <h3>Сохранить сборку</h3>
            <div className="form-group">
              <label>Название</label>
              <input
                type="text"
                value={buildName}
                onChange={(e) => setBuildName(e.target.value)}
                placeholder="Моя игровая сборка"
              />
            </div>
            <div className="form-group">
              <label>Описание (необязательно)</label>
              <textarea
                value={buildDesc}
                onChange={(e) => setBuildDesc(e.target.value)}
                placeholder="Комментарий к сборке..."
                rows={3}
              />
            </div>
            <div className="modal-actions">
              <button className="btn-secondary" onClick={() => setShowSaveModal(false)}>Отмена</button>
              <button className="btn-primary" onClick={handleSave} disabled={saving}>
                {saving ? 'Сохранение...' : 'Сохранить'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
