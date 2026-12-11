import { useState } from 'react';
import { Lock, Mail, User, ShieldCheck, ArrowRight } from 'lucide-react';
import { apiGet, apiPost, DEMO_USER_ID } from '../api';
import { setCurrentUserId } from '../sesion';

export default function Auth({ onAutenticado }) {
  const [modo, setModo] = useState('login');
  const [nombre, setNombre] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [aceptaPrivacidad, setAceptaPrivacidad] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function submit(e) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      if (modo === 'registro') {
        if (!nombre.trim()) throw new Error('Ingresa tu nombre para identificarte en tu comunidad.');
        if (!aceptaPrivacidad) throw new Error('Debes aceptar la política de protección de datos personales.');
        await apiPost('/auth/register', { email: email.trim(), password, full_name: nombre.trim() });
      }

      const apiBase = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1').replace(/\/$/, '');
      const formBody = new URLSearchParams({ username: email.trim(), password });
      const res = await fetch(`${apiBase}/auth/jwt/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: formBody,
      });
      if (!res.ok) throw new Error('Credenciales inválidas o servicio de usuarios no disponible.');
      const data = await res.json();
      localStorage.setItem('token', data.access_token);

      let userId = DEMO_USER_ID;
      try {
        const perfil = await apiGet('/users/me');
        if (perfil?.id) userId = perfil.id;
      } catch {
        // Respaldo a DEMO_USER_ID mientras /users/me no esté conectado en api.js
      }
      setCurrentUserId(userId);
      onAutenticado({ id: userId, email: email.trim(), nombre: nombre.trim() || email.split('@')[0] });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  function entrarModoDemo() {
    setCurrentUserId(DEMO_USER_ID);
    onAutenticado({ id: DEMO_USER_ID, nombre: 'Usuario de prueba', email: 'demo@comunida.cl' });
  }

  return (
    <div className="min-h-screen bg-[#F7F5F0] flex flex-col justify-center items-center px-4 py-8">
      <div className="w-full max-w-md space-y-6">
        <div className="text-center space-y-2">
          <div className="w-12 h-12 rounded-2xl bg-[#191F8A] text-white flex items-center justify-center mx-auto shadow-sm">
            <svg 
              xmlns="http://w3.org" 
              viewBox="0 0 24 24" 
              fill="none" 
              stroke="currentColor" 
              strokeWidth="2" 
              strokeLinecap="round" 
              strokeLinejoin="round" 
              className="w-6 h-6"
            >
              <path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4Z" />
              <path d="M3 6h18" />
              <path d="M16 10a4 4 0 0 1-8 0" />
            </svg>
          </div>
          <b> <h1 className="font-['Timmana',sans-serif] text-3xl font-bold text-stone-900"> ComUnida </h1> </b>
          <p className="text-xs text-stone-500">Compras colectivas privadas para edificios y barrios</p>
        </div>

        <div className="bg-white rounded-3xl p-6 sm:p-8 border border-stone-200/80 shadow-sm space-y-5">
          <div className="grid grid-cols-2 bg-stone-100 p-1 rounded-xl text-xs font-semibold">
            <button
              type="button"
              onClick={() => { setModo('login'); setError(''); }}
              className={`py-2 rounded-lg transition-all cursor-pointer ${
                modo === 'login' ? 'bg-white text-[#535BE0] shadow-sm' : 'text-stone-500'
              }`}
            >
              Iniciar sesión
            </button>
            <button
              type="button"
              onClick={() => { setModo('registro'); setError(''); }}
              className={`py-2 rounded-lg transition-all cursor-pointer ${
                modo === 'registro' ? 'bg-white text-[#535BE0] shadow-sm' : 'text-stone-500'
              }`}
            >
              Crear cuenta
            </button>
          </div>

          <form onSubmit={submit} className="space-y-4">
            {modo === 'registro' && (
              <label className="block space-y-1 text-xs">
                <span className="font-semibold text-stone-700">Nombre y apellido *</span>
                <div className="relative">
                  <input
                    required
                    type="text"
                    value={nombre}
                    onChange={(e) => setNombre(e.target.value)}
                    placeholder="Ej. Camila Soto"
                    className="w-full bg-stone-50 border border-stone-200 rounded-xl py-3 pl-10 pr-4 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white"
                  />
                  <User className="w-4 h-4 text-stone-400 absolute left-3.5 top-3.5" />
                </div>
              </label>
            )}

            <label className="block space-y-1 text-xs">
              <span className="font-semibold text-stone-700">Correo electrónico *</span>
              <div className="relative">
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="vecino@correo.cl"
                  className="w-full bg-stone-50 border border-stone-200 rounded-xl py-3 pl-10 pr-4 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white"
                />
                <Mail className="w-4 h-4 text-stone-400 absolute left-3.5 top-3.5" />
              </div>
            </label>

            <label className="block space-y-1 text-xs">
              <span className="font-semibold text-stone-700">Contraseña *</span>
              <div className="relative">
                <input
                  required
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  className="w-full bg-stone-50 border border-stone-200 rounded-xl py-3 pl-10 pr-4 text-sm focus:outline-none focus:ring-2 focus:ring-[#535BE0] focus:bg-white"
                />
                <Lock className="w-4 h-4 text-stone-400 absolute left-3.5 top-3.5" />
              </div>
            </label>

            {modo === 'registro' && (
              <label className="flex items-start gap-2.5 text-[11px] text-stone-600 cursor-pointer pt-1">
                <input
                  type="checkbox"
                  checked={aceptaPrivacidad}
                  onChange={(e) => setAceptaPrivacidad(e.target.checked)}
                  className="mt-0.5 accent-[#535BE0]"
                />
                <span>
                  Acepto el tratamiento mínimo de mis datos personales y el derecho a solicitar su eliminación total según la Ley de Protección de Datos.
                </span>
              </label>
            )}

            {error && (
              <p className="text-sm text-red-700 bg-red-50 border border-red-200 rounded-xl p-3">
                {error}
              </p>
            )}

            <button
              disabled={loading}
              className="w-full bg-[#535BE0] hover:bg-[#191F8A] disabled:bg-stone-300 text-white text-sm font-semibold py-3.5 rounded-full flex items-center justify-center gap-2 shadow-sm transition-colors cursor-pointer"
            >
              {loading ? 'Verificando…' : modo === 'login' ? 'Ingresar' : 'Registrarme y continuar'}
              <ArrowRight className="w-4 h-4" />
            </button>
          </form>

          <div className="pt-2 border-t border-stone-100">
            <button
              type="button"
              onClick={entrarModoDemo}
              className="w-full bg-[#E1E2FA]/70 hover:bg-[#E1E2FA] text-[#535BE0] text-xs font-bold py-2.5 rounded-full transition-colors cursor-pointer"
            >
              Continuar con usuario de prueba ({DEMO_USER_ID.slice(0, 8)})
            </button>
          </div>
        </div>

      </div>
    </div>
  );
}