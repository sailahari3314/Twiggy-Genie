.PHONY: api web eval test
api:
	cd backend && uvicorn app.main:app --reload --port 8000
web:
	cd frontend && npm run dev
eval:
	cd backend && python ../scripts/evaluate.py
test:
	cd backend && pytest -q
