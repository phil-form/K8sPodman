# Image Node.js complète (Debian) : outils de compilation présents
# pour les modules natifs (bcrypt, sqlite3) si nécessaire
FROM node:22

WORKDIR /app

# Dépendances d'abord (cache). ts-node (dépendance de dev) est
# nécessaire à l'exécution : pas de --omit=dev
COPY package.json package-lock.json ./
RUN npm ci

# Code de l'application
COPY tsconfig.json ./
COPY src/ src/

EXPOSE 3000

ENTRYPOINT ["npm", "start"]
