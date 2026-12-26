# Alertas de ofertas iPhone – Entel Perú

Revisa el catálogo de Apple de Entel cada 15 minutos (GitHub Actions) y te avisa por Telegram
cuando un iPhone **con stock** tiene un descuento grande o baja del precio que tú pusiste.

## Configuración (`config.json`)

- `descuento_minimo`: % de descuento sobre el precio regular para avisar (ej. 30).
- `modelos`: precio máximo por modelo. El texto se busca dentro del nombre,
  ej. `"iPhone 16 Pro": 2800` → avisa si cualquier iPhone 16 Pro con stock cuesta ≤ S/ 2,800.
- `solo_modelos_de_la_lista`: si es `true`, solo avisa por los modelos de la lista.

Solo avisa una vez por novedad: cuando vuelve el stock o cuando baja el precio.

## Puesta en marcha

1. Telegram: habla con @BotFather → `/newbot` → copia el **token**.
   Escríbele cualquier cosa a tu bot y abre
   `https://api.telegram.org/bot<TOKEN>/getUpdates` → copia `"chat":{"id": ...}`.
2. GitHub: sube esta carpeta a un repositorio nuevo.
3. En el repo: Settings → Secrets and variables → Actions → New repository secret:
   `TELEGRAM_TOKEN` y `TELEGRAM_CHAT_ID`.
4. Actions → "Monitor ofertas iPhone Entel" → Run workflow → marca "prueba" → te debe llegar un mensaje.

Repo público = minutos de Actions ilimitados. Si es privado, cambia el cron a `*/30` para no pasar los 2,000 min/mes gratis.

## Probar en tu Mac

    PRUEBA=1 python3 monitor.py
