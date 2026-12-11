# TODO_GNS3_SYNC

## But
Corriger l’erreur “Erreur lors de la synchronisation depuis GNS3”.

## Constat (à partir du code)
- L’UI React appelle `POST /api/v1/gns3/sync` (ou équivalent) via `TopologySync.tsx`.
- Le backend FastAPI expose `POST /gns3/sync` dans `backend/app/api/v1/endpoints/gns3.py`.
- Le endpoint délègue au service legacy `web/app/services/gns3.py` via import dynamique.
- Le legacy service tente de construire une URL via :
  - `return f"{GNS3_URL.rstrip('/')}\\{path.lstrip('/')}"`
  - **Problème probable sous Windows** : l’assemblage avec `\\` produit une URL invalide (chemin Windows au lieu de `/`).

## Plan (corriger puis tester)
- [ ] Corriger `_build_url()` dans `web/app/services/gns3.py` pour concaténer correctement avec `/` (pas de `\\`).
- [ ] Ajouter un log minimal de l’URL finale (optionnel) ou faciliter le diagnostic en cas d’échec.
- [ ] Mettre à jour `backend/app/api/v1/endpoints/gns3.py` si nécessaire pour exposer un message d’erreur plus riche (si l’erreur persiste).
- [ ] Tester : lancer la sync quand `gns3_project_id` est vide (chemin “no project id”).
- [ ] Tester : lancer la sync avec un `project_id` explicite.

## Check d’environnement à noter
- `GNS3_URL` (ex: `http://localhost:3080/v2`)
- `GNS3_TOKEN` ou `GNS3_API_KEY`
- `GNS3_AUTH_TYPE`


