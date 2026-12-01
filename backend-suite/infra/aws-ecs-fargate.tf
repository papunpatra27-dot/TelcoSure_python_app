resource "aws_ecs_cluster" "telcosure_core" {
  name = "telcosure-django-ecs"
  setting {
    name  = "containerInsights"
    value = "enabled"
  }
}

resource "aws_ecs_task_definition" "django_core" {
  family                   = "telcosure-django-core"
  requires_compatibilities = ["FARGATE"]
  network_mode             = "awsvpc"
  cpu                      = "4096"
  memory                   = "8192"
  execution_role_arn       = var.ecs_execution_role_arn
  task_role_arn            = var.ecs_task_role_arn

  container_definitions = jsonencode([
    {
      name      = "django-core"
      image     = "${var.ecr_repo_url}/django-core:latest"
      essential = true
      portMappings = [{ containerPort = 8001, protocol = "tcp" }]
      healthCheck = {
        command     = ["CMD-SHELL", "curl -f http://localhost:8001/healthz || exit 1"]
        interval    = 15
        timeout     = 3
        retries     = 3
      }
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          awslogs-group         = "/ecs/telcosure-django-core"
          awslogs-region        = var.aws_region
          awslogs-stream-prefix = "ecs"
        }
      }
    }
  ])
}

resource "aws_ecs_service" "django_core" {
  name            = "telcosure-django-core"
  cluster         = aws_ecs_cluster.telcosure_core.id
  task_definition = aws_ecs_task_definition.django_core.arn
  desired_count   = 6
  launch_type     = "FARGATE"

  network_configuration {
    subnets         = var.private_subnet_ids
    security_groups = [var.ecs_sg_id]
  }
}
