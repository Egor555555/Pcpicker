import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../services/api';
import '../styles/HomePage.css';

const PURPOSES = [
  { value: 'gaming', label: 'Игровой ПК' },
  { value: 'office', label: 'Офисная работа' },
  { value: 'graphics', label: 'Работа с графикой' },
  { value: 'development', label: 'Разработка ПО' },
  { value: 'universal', label: 'Универсальный' },
];

export default function HomePage() {
  const [purpose, setPurpose] = useState('');
  const [budget, setBudget] = useState('');
  const [cpuManufacturer, setCpuManufacturer] = useState('');
  const [storageType, setStorageType] = useState('');
  const [rgbLighting, setRgbLighting] = useState(false);
  const [wifiMotherboard, setWifiMotherboard] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errors, setErrors] = useState({});
  const navigate = useNavigate();

  useEffect(() => {
    const saved = localStorage.getItem('configForm');
    if (saved) {
      try {
        const data = JSON.parse(saved);
        setPurpose(data.purpose || '');
        setBudget(data.budget || '');
        setCpuManufacturer(data.cpuManufacturer || '');
        setStorageType(data.storageType || '');
        setRgbLighting(data.rgbLighting || false);
        setWifiMotherboard(data.wifiMotherboard || false);
      } catch {}
    }
  }, []);

  useEffect(() => {
    localStorage.setItem('configForm', JSON.stringify({
      purpose, budget, cpuManufacturer, storageType, rgbLighting, wifiMotherboard,
    }));
  }, [purpose, budget, cpuManufacturer, storageType, rgbLighting, wifiMotherboard]);

  const validate = () => {
    const errs = {};
    if (!purpose) errs.purpose = 'Выберите назначение ПК';
    if (!budget) errs.budget = 'Введите бюджет';
    else if (parseFloat(budget) <= 0) errs.budget = 'Бюджет должен быть больше 0';
    else if (isNaN(parseFloat(budget))) errs.budget = 'Введите числовое значение';
    setErrors(errs);
    return Object.keys(errs).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validate()) return;

    setLoading(true);
    try {
      const requestData = {
        purpose,
        budget: parseFloat(budget),
        preferences: {
          cpu_manufacturer: cpuManufacturer || null,
          storage_type: storageType || 'SSD',
          rgb_lighting: rgbLighting,
          wifi_motherboard: wifiMotherboard,
        },
      };
      const result = await api.config.generate(requestData);
      navigate('/results', { state: { config: result, budget: parseFloat(budget) } });
    } catch (err) {
      setErrors({ form: err.message });
    } finally {
      setLoading(false);
    }
  };

  const Chip = ({ label, selected, onClick }) => (
    <button type="button" className={`chip ${selected ? 'sel' : ''}`} onClick={onClick}>
      {label}
    </button>
  );

  const formatBudget = (val) => {
    const num = val.replace(/\D/g, '');
    if (!num) return '';
    return Number(num).toLocaleString('ru-RU');
  };

  return (
    <div className="home-page">
      <section className="hero">
        <h1>Подбор конфигурации компьютера</h1>
        <p>Укажите параметры, и система автоматически подберёт совместимые комплектующие в рамках вашего бюджета</p>
      </section>

      <div className="config-form">
        <h2>Параметры подбора</h2>
        <p className="form-subtitle">Заполните основные поля для начала подбора</p>

        {errors.form && <div className="error-banner">{errors.form}</div>}

        <form onSubmit={handleSubmit}>
          <div className="form-row">
            <div className="field">
              <label>Назначение компьютера</label>
              <div className={`sel-mock ${errors.purpose ? 'error' : ''}`}>
                <select value={purpose} onChange={(e) => setPurpose(e.target.value)}>
                  <option value="">Выберите...</option>
                  {PURPOSES.map((p) => (
                    <option key={p.value} value={p.value}>{p.label}</option>
                  ))}
                </select>
              </div>
              {errors.purpose && <div className="error-text">{errors.purpose}</div>}
            </div>
            <div className="field">
              <label>Бюджет (руб.)</label>
              <div className={`input-mock ${errors.budget ? 'error' : ''}`}>
                <input
                  type="text"
                  inputMode="numeric"
                  value={budget}
                  onChange={(e) => setBudget(e.target.value.replace(/\s/g, ''))}
                  placeholder="80 000"
                />
                <span className="input-suffix">₽</span>
              </div>
              {errors.budget && <div className="error-text">{errors.budget}</div>}
            </div>
          </div>

          <div className="extra-block">
            <div className="extra-title">Дополнительные предпочтения</div>
            <div className="extra-row">
              <div className="field">
                <label>Производитель процессора</label>
                <div className="chip-group">
                  <Chip label="Intel" selected={cpuManufacturer === 'Intel'} onClick={() => setCpuManufacturer(cpuManufacturer === 'Intel' ? '' : 'Intel')} />
                  <Chip label="AMD" selected={cpuManufacturer === 'AMD'} onClick={() => setCpuManufacturer(cpuManufacturer === 'AMD' ? '' : 'AMD')} />
                  <Chip label="Любой" selected={cpuManufacturer === ''} onClick={() => setCpuManufacturer('')} />
                </div>
              </div>
              <div className="field">
                <label>Накопитель</label>
                <div className="chip-group">
                  <Chip label="SSD" selected={storageType === 'SSD' || storageType === ''} onClick={() => setStorageType(storageType === 'SSD' ? '' : 'SSD')} />
                  <Chip label="HDD" selected={storageType === 'HDD'} onClick={() => setStorageType(storageType === 'HDD' ? '' : 'HDD')} />
                  <Chip label="Оба" selected={storageType === 'both'} onClick={() => setStorageType(storageType === 'both' ? '' : 'both')} />
                </div>
              </div>
              <div className="field">
                <label>RGB-подсветка</label>
                <div className="chip-group">
                  <Chip label="Да" selected={rgbLighting} onClick={() => setRgbLighting(true)} />
                  <Chip label="Нет" selected={!rgbLighting} onClick={() => setRgbLighting(false)} />
                </div>
              </div>
            </div>
            <div className="wifi-row">
              <label className="wifi-label">
                <input type="checkbox" checked={wifiMotherboard} onChange={(e) => setWifiMotherboard(e.target.checked)} />
                <span>Wi-Fi на материнской плате</span>
              </label>
            </div>
          </div>

          <button type="submit" className="btn-primary btn-big" disabled={loading}>
            {loading ? 'Подбираем...' : 'Подобрать конфигурацию'}
          </button>
        </form>
      </div>
    </div>
  );
}
