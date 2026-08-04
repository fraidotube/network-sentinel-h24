# Deployment rapido

1. Eseguire un backup della cartella persistente `/data`.
2. Copiare:
   - `Dockerfile`
   - `requirements.txt`
   - `fritz_influx.py`
   - `telegram_bot.py`
   - `docker-compose.yml`
3. Sostituire esclusivamente i placeholder locali.
4. Ricreare l'applicazione Compose.
5. Controllare i log dei due container applicativi.
6. Verificare `/menu`.
7. Testare il controllo Internet su un dispositivo non critico.
8. Testare la modalità emergenza e il ripristino degli stati.
