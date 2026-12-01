.PHONY: proto up down migrate test lint load-test-1m

proto:
	python3 -m grpc_tools.protoc -I./protos \
		--python_out=./services/fastapi_gateway/app/generated \
		--grpc_python_out=./services/fastapi_gateway/app/generated \
		./protos/telcosure.proto

up:
	docker compose -f infra/docker-compose.yml up -d --build

down:
	docker compose -f infra/docker-compose.yml down -v

migrate:
	docker compose -f infra/docker-compose.yml exec django-core python manage.py migrate
	docker compose -f infra/docker-compose.yml exec django-core python manage.py migrate --database=billing_mysql

test:
	python3 -m unittest discover -s tests -p "test_*.py" -v

lint:
	ruff check services/ tests/

load-test-1m:
	locust -f tests/locustfile_1m_rph.py --headless -u 450 -r 30 -t 10m --host http://localhost:8080
