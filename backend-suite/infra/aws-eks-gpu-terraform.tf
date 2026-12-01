terraform {
  required_version = ">= 1.9.0"
  required_providers {
    aws = { source = "hashicorp/aws", version = "~> 5.80" }
  }
}

module "eks" {
  source  = "terraform-aws-modules/eks/aws"
  version = "~> 20.31"

  cluster_name    = "telcosure-prod-eks"
  cluster_version = "1.31"
  vpc_id          = var.vpc_id
  subnet_ids      = var.private_subnet_ids

  eks_managed_node_groups = {
    api_compute = {
      instance_types = ["c7i.2xlarge"]
      min_size       = 4
      max_size       = 24
      desired_size   = 6
      labels         = { workload = "api-gateway" }
    }
    gpu_rag_inference = {
      ami_type       = "AL2023_x86_64_NVIDIA"
      instance_types = ["g5.2xlarge"]
      min_size       = 1
      max_size       = 6
      desired_size   = 2
      labels         = { workload = "ai-gpu-node", accelerator = "nvidia-a10g" }
      taints = [{
        key    = "nvidia.com/gpu"
        value  = "true"
        effect = "NO_SCHEDULE"
      }]
    }
  }
}
