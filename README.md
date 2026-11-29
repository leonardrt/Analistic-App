# Analistic-App

Plataforma de análisis estadístico de partidos NBA.
Estima la probabilidad de cada resultado para apoyar la toma de decisiones
antes de realizar una apuesta en una plataforma externa.

> **Las probabilidades son estimaciones estadísticas sujetas a error.
> No constituyen consejo de apuesta ni garantía de resultado.**

---

## Estado actual

| Componente | Estado |
|---|---|
| Backend FastAPI | ✅ Fase 1 — ELO baseline |
| Conector BallDontLie | ✅ Demo mode + Live (requiere API key) |
| Motor ELO | ✅ Implementado y testeado |
| Base de datos | ✅ Esquema completo + migraciones Alembic |
| Frontend Next.js | ✅ Partidos · Rankings · Validación |
| Odds / Value | ✅ Fase 2 — The Odds API connector + sync |
| Validación del modelo | ✅ Fase 2 — GET /api/v1/validation/accuracy |
| Logistic Regression (lr_v1) | ✅ Fase 3 — forma reciente + b2b (train con ≥50 partidos) |
| Autenticación / Suscripciones | 🔜 Fase 4 |

---

## Requisitos

- **Docker + Docker Compose** (para la base de datos)
- **Python 3.12+**
- **Node.js 20+**

---

## Instalación rápida (modo demo — sin API keys)

```bash
# 1. Clonar y entrar al directorio
cd Analistic-App

# 2. Copiar variables de entorno
cp .env.example .env
# DEMO_MODE=true viene por defecto — no necesitas API keys

# 3. Levantar PostgreSQL
docker compose up -d db

# 4. Instalar dependencias del backend
cd backend
pip install -r requirements.txt

# 5. Ejecutar migraciones
alembic upgrade head

# 6. Iniciar el backend
uvicorn app.main:app --reload
# → http://localhost:8000
# → Docs: http://localhost:8000/docs

# 7. En otra terminal — frontend
cd ../frontend
npm install
npm run dev
# → http://localhost:3000
```

---

## Ejecutar tests

```bash
cd backend
pytest tests/ -v --cov=app --cov-report=term-missing
```

Tests incluidos:
- `test_elo.py` — 18 tests del motor estadístico
- `test_balldontlie.py` — 10 tests del conector (modo demo)
- `test_api.py` — Tests de endpoints FastAPI

---

## Activar datos reales (opcional)

1. Registrarse gratis en https://www.balldontlie.io/#get-started
2. Agregar la clave al `.env`:
   ```
   DEMO_MODE=false
   BALLDONTLIE_API_KEY=tu_clave_aqui
   ```
3. Ejecutar sincronización inicial:
   ```bash
   # Desde Python (o via endpoint /docs)
   python -c "
   from app.database import db_session
   from app.connectors.balldontlie import BallDontLieConnector
   from app.ingestion.sync_teams import sync_teams
   from app.ingestion.sync_games import sync_games
   from app.config import settings

   connector = BallDontLieConnector(api_key=settings.balldontlie_api_key)
   with db_session() as db:
       sync_teams(db, connector)
       sync_games(db, connector, season=settings.nba_current_season)
   "
   ```

---

## Arquitectura

```
backend/
├── app/
│   ├── config.py          Configuración (env vars)
│   ├── database.py        SQLAlchemy engine + sessions
│   ├── models/            ORM models (Team, Game, TeamElo, Prediction, Odds, Log)
│   ├── schemas/           Pydantic schemas (API responses)
│   ├── connectors/        Adaptadores externos (BallDontLie)
│   ├── ingestion/         Pipelines ETL (sync_teams, sync_games)
│   ├── engine/            Motor estadístico (ELO, features, predictor)
│   ├── api/               FastAPI routers
│   └── scheduler.py       Jobs automáticos (APScheduler)
└── tests/
    ├── fixtures/          Datos de demo (JSON)
    ├── test_elo.py        Tests motor estadístico
    ├── test_balldontlie.py Tests conector
    └── test_api.py        Tests endpoints
```

---

## Decisiones de arquitectura documentadas

| Decisión | Razón |
|---|---|
| APScheduler en lugar de Celery/Redis | Suficiente para 1 liga. Celery entra en Fase 4+ |
| ELO como baseline | Validado públicamente (FiveThirtyEight). Modelos complejos solo si mejoran Brier score |
| SQLite en tests | Evita dependencia de PostgreSQL en CI |
| `is_demo` en cada registro | Distinción explícita entre datos reales y de demostración |
| Pronósticos versionados | Nunca se modifica un registro existente |

---

## Fases de desarrollo

- **Fase 1 ✅:** NBA · ELO baseline · BallDontLie gratuito · API + UI básica
- **Fase 2 ✅:** The Odds API · Value indicators · Validación temporal del modelo
- **Fase 3 ✅:** Logistic regression sobre ELO + descanso + forma reciente · UI validación
- **Fase 4:** Autenticación · Suscripciones · MLB segundo deporte
- **Fase 5:** Soccer/NFL · Alertas · Mobile

---

## Variables de entorno

Ver `.env.example` para la lista completa. Nunca commitear `.env` con secretos.

---

## Licencias y términos

- **BallDontLie API:** Verificar términos en https://www.balldontlie.io/#terms antes de producción comercial.
- **The Odds API:** Verificar términos en https://the-odds-api.com/terms-and-conditions.html
- **stats.nba.com:** Uso no oficial. Revisar términos de NBA antes de producción.
