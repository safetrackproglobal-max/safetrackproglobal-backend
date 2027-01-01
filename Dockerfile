FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender1 \
    tesseract-ocr \
    libgomp1 \
    libpq-dev \
    gcc \
    qpdf \
    libqpdf-dev \
    pkg-config \
    wget \
    curl \
    libpango-1.0-0 \
    libpangoft2-1.0-0 \
    libpangocairo-1.0-0 \
    libcairo2 \
    libgdk-pixbuf-2.0-0 \
    libffi-dev \
    shared-mime-info \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir --upgrade pip

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app.py .
COPY classes.py .
COPY models.py .
COPY HSE.py .
COPY safetytrack_bridge.py .
COPY usermodels.py .
COPY language_middleware.py .
COPY extensions.py .
COPY pdf_edit_engine.py .
COPY permit_templates.py .
COPY docgen_library.py .
COPY env_documents.py .
COPY env_analytics.py .
COPY social_auth.py .
COPY lift_calc.py .
COPY lift_engineering.py .
COPY lift_charts.py .
COPY lift_path.py .
COPY lift_ground.py .
COPY lift_site.py .
COPY lift_dxf.py .
COPY lift_rigging.py .
COPY enterprise_sso.py .
COPY weather_safety.py .
COPY cn_rules.py .
COPY ipintel.py .
COPY geo/ ./geo/
COPY vision_model.py .
COPY industry_hazards.py .
COPY ghs_labels.py .
COPY sat_engine.py .
COPY esrs_xbrl.py .
COPY hse_planner.py .
COPY project_import.py .
COPY doc_links.py .
COPY tender_helper.py .
COPY site_watch.py .
COPY site_brief.py .
COPY site_ready.py .
COPY site_week.py .
COPY site_work.py .
COPY site_ahead.py .
COPY site_score.py .
COPY project_templates.py .
COPY connectors.py .
COPY registers.py .
COPY lawwatch.py .
COPY web_push.py .
COPY sql/ ./sql/
COPY detector/ ./detector/

RUN mkdir -p uploads detection_results generated_certificates generated_documents sessions static model_cache

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CUDA_VISIBLE_DEVICES=-1 \
    TF_CPP_MIN_LOG_LEVEL=2 \
    OMP_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1

EXPOSE 8000

CMD gunicorn app:app \
    --bind 0.0.0.0:${PORT:-8000} \
    --worker-class geventwebsocket.gunicorn.workers.GeventWebSocketWorker \
    --workers 1 \
    --timeout 900 \
    --graceful-timeout 60 \
    --access-logfile - \
    --error-logfile -

