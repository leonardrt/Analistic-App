"use client";

import { useState } from "react";
import { register } from "@/lib/api";

export default function RegisterPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await register(email, password);
      window.location.href = "/login";
    } catch (err: unknown) {
      const status = (err as { status?: number }).status;
      setError(
        status === 409
          ? "Ya existe una cuenta con ese email."
          : "Error al crear la cuenta."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="mx-auto mt-16 max-w-sm">
      <h1 className="mb-6 text-2xl font-bold text-white">Crear cuenta</h1>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="mb-1 block text-sm text-zinc-400">Email</label>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            className="w-full rounded border border-zinc-700 bg-zinc-900 px-3 py-2 text-white focus:border-indigo-500 focus:outline-none"
          />
        </div>
        <div>
          <label className="mb-1 block text-sm text-zinc-400">
            Contraseña <span className="text-zinc-600">(mín. 8 caracteres)</span>
          </label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
            minLength={8}
            className="w-full rounded border border-zinc-700 bg-zinc-900 px-3 py-2 text-white focus:border-indigo-500 focus:outline-none"
          />
        </div>

        {error && (
          <p className="rounded bg-red-900/40 px-3 py-2 text-sm text-red-400">{error}</p>
        )}

        <button
          type="submit"
          disabled={loading}
          className="w-full rounded bg-indigo-600 px-4 py-2 font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
        >
          {loading ? "Creando cuenta…" : "Registrarse gratis"}
        </button>
      </form>

      <div className="mt-4 rounded border border-zinc-800 bg-zinc-900/50 p-3 text-xs text-zinc-500">
        <p className="font-semibold text-zinc-400">Plan gratuito incluye:</p>
        <ul className="mt-1 list-inside list-disc space-y-0.5">
          <li>Probabilidades ELO para NBA y MLB</li>
          <li>Ranking de equipos</li>
          <li>Historial de validación del modelo</li>
        </ul>
        <p className="mt-2 font-semibold text-zinc-400">Premium añade:</p>
        <ul className="mt-1 list-inside list-disc space-y-0.5">
          <li>Indicadores de valor vs. cuotas del mercado</li>
        </ul>
      </div>

      <p className="mt-4 text-center text-sm text-zinc-500">
        ¿Ya tienes cuenta?{" "}
        <a href="/login" className="text-indigo-400 hover:text-indigo-300">
          Iniciar sesión
        </a>
      </p>
    </div>
  );
}
