FROM node:22-alpine AS build
WORKDIR /app/code/frontend
COPY code/frontend/package*.json ./
RUN npm install
COPY code/frontend/ .
# Frontend test type checks share these fixtures with the backend.
COPY code/backend/app/domain/content/curriculum.json ../backend/app/domain/content/curriculum.json
COPY code/backend/app/domain/learner/assessment_items.json ../backend/app/domain/learner/assessment_items.json
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /app/code/frontend/dist /usr/share/nginx/html

