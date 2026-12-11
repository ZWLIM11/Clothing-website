FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python manage.py collectstatic --noinput && rm -f .local-key && useradd -m studio && mkdir -p private && chown studio:studio private
USER studio
EXPOSE 8000
CMD ["waitress-serve","--listen=0.0.0.0:8000","studio.wsgi:application"]
