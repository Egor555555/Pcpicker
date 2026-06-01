const API_BASE = process.env.REACT_APP_API_URL || 'http://localhost:8000';

function getHeaders() {
  const headers = { 'Content-Type': 'application/json' };
  const token = localStorage.getItem('token');
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  return headers;
}

async function request(url, options = {}) {
  const response = await fetch(`${API_BASE}${url}`, {
    ...options,
    headers: { ...getHeaders(), ...options.headers },
  });

  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: 'Ошибка запроса' }));
    throw new Error(error.detail || error.message || 'Ошибка запроса');
  }

  if (response.status === 204) return null;
  return response.json();
}

export const api = {
  auth: {
    register: (data) => request('/api/auth/register', { method: 'POST', body: JSON.stringify(data) }),
    login: (data) => request('/api/auth/login', { method: 'POST', body: JSON.stringify(data) }),
    getMe: () => request('/api/auth/me'),
  },

  config: {
    generate: (data) => request('/api/config/generate', { method: 'POST', body: JSON.stringify(data) }),
  },

  components: {
    list: (params = {}) => {
      const qs = new URLSearchParams();
      if (params.category) qs.set('category', params.category);
      if (params.min_price) qs.set('min_price', params.min_price);
      if (params.max_price) qs.set('max_price', params.max_price);
      if (params.store) qs.set('store', params.store);
      return request(`/api/components?${qs}`);
    },
    get: (id) => request(`/api/components/${id}`),
  },

  builds: {
    list: () => request('/api/builds'),
    get: (id) => request(`/api/builds/${id}`),
    create: (data) => request('/api/builds', { method: 'POST', body: JSON.stringify(data) }),
    delete: (id) => request(`/api/builds/${id}`, { method: 'DELETE' }),
  },
};
