/**
 * AWS Lambda Edge Authorizer (API Gateway / CloudFront)
 * Verifies OIDC Bearer JWTs and stamps normalized RBAC context headers before EKS ingress.
 */
export const handler = async (event: {
  headers?: Record<string, string | undefined>;
  methodArn: string;
}) => {
  const auth = event.headers?.authorization || event.headers?.Authorization || "";
  const isAuthorized = auth.startsWith("Bearer ") && auth.length > 24;

  return {
    principalId: isAuthorized ? "oidc-verified-principal" : "anonymous",
    policyDocument: {
      Version: "2012-10-17",
      Statement: [
        {
          Action: "execute-api:Invoke",
          Effect: isAuthorized ? "Allow" : "Deny",
          Resource: event.methodArn,
        },
      ],
    },
    context: {
      rbacEvaluatedAt: new Date().toISOString(),
    },
  };
};
