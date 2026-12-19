# RELIEF360 (RESQ-X) — Private VPN & SSM Tunnel Architecture Blueprint (`VPN_SETUP.md`)

**Status:** Design Blueprint Ready (Not Deployed — Deferred for Private-Subnet / Production Cutover)  
**VPC:** `vpc-082253a0f65b3e88e` (`172.31.0.0/16`) | **Region:** `ap-south-1`

> [!NOTE]
> Live AWS discovery (`aws ec2 describe-client-vpn-endpoints`, `describe-vpn-gateways`, `describe-vpn-connections`, `describe-instances`) confirmed **zero** existing VPN endpoints or EC2 bastion hosts. Because `resqx-db` is currently `PubliclyAccessible = true`, Option C (`/32` SG allowlisting + `verify-full` TLS) is recommended for immediate `$0` hackathon connectivity. Use this guide when transitioning `resqx-db` to **private subnets (`PubliclyAccessible = false`)** or eliminating dynamic developer ISP IP rotations.

---

## 1. Option B — AWS Client VPN Architecture (Recommended for Production Team Access)

### 1.1 Prerequisites
1. **Private Subnets for RDS:** Provision at least two private subnets in `vpc-082253a0f65b3e88e` (e.g., `172.31.64.0/20` in `ap-south-1a` and `172.31.80.0/20` in `ap-south-1b`) with a route table pointing only to `local` (no IGW route), move `resqx-db` into those subnets, and set `PubliclyAccessible = false`.
2. **VPN Client CIDR:** Choose a non-overlapping `/22` CIDR outside `172.31.0.0/16`, such as `10.250.0.0/22` (minimum `/22` required by AWS Client VPN).
3. **Authentication Choice:**
   - *Mutual TLS (Certificate-based)* via EasyRSA + AWS Certificate Manager (ACM) server cert + client certs per developer, **OR**
   - *Federated SAML 2.0 Authentication* integrated with **AWS IAM Identity Center** (`RELIEF360-Developers` group from Phase 1).
4. **DNS Resolution:** Enable VPC DNS resolution (`enableDnsSupport = true`, `enableDnsHostnames = true`) and pass VPC DNS resolver (`172.31.0.2`) to the Client VPN endpoint so `resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com` resolves to its private `172.31.x.x` IP when connected to the VPN.

### 1.2 Target Security Group Design
- Create **`sg-resqx-client-vpn`** (`resqx-client-vpn-sg`) attached to the Client VPN network associations.
- Add an **additive** rule to **`sg-095a9a57b7cbebb79`** (`resqx-rds-sg`):
  - **Type:** PostgreSQL (`TCP 5432`)
  - **Source:** `sg-resqx-client-vpn` (SG-to-SG reference; avoids exposing `5432` to public IPs)
- Enable **Split Tunnel (`--split-tunnel`)** so only `172.31.0.0/16` traffic routes through AWS, preventing unnecessary internet NAT/egress charges.

### 1.3 Reference Creation Commands (DO NOT RUN WITHOUT APPROVAL & COST SIGN-OFF)

```powershell
# 1. Create Client VPN Endpoint (example using mutual auth ACM ARNs)
aws ec2 create-client-vpn-endpoint `
  --region ap-south-1 `
  --client-cidr-block "10.250.0.0/22" `
  --server-certificate-arn "<ACM_SERVER_CERT_ARN>" `
  --authentication-options "Type=certificate-authentication,MutualAuthentication={ClientRootCertificateChainArn=<ACM_CLIENT_CA_ARN>}" `
  --connection-log-options "Enabled=false" `
  --dns-servers "172.31.0.2" `
  --split-tunnel `
  --vpc-id vpc-082253a0f65b3e88e `
  --security-group-ids <CLIENT_VPN_SG_ID> `
  --description "RELIEF360 RDS Team Client VPN"

# 2. Associate with 1 VPC subnet (minimum for dev) or 2 subnets (HA)
aws ec2 associate-client-vpn-target-network `
  --region ap-south-1 `
  --client-vpn-endpoint-id <CVPN_ENDPOINT_ID> `
  --subnet-id <TARGET_SUBNET_ID>

# 3. Authorize VPC access for all VPN users (or specific Identity Center Group ID)
aws ec2 authorize-client-vpn-ingress `
  --region ap-south-1 `
  --client-vpn-endpoint-id <CVPN_ENDPOINT_ID> `
  --target-network-cidr "172.31.0.0/16" `
  --authorize-all-groups
```

### 1.4 Estimated AWS Client VPN Cost (`ap-south-1`)
- **Endpoint Subnet Association:** ~`$0.10/hour` per associated subnet ≈ **`$73.00/month`** (1 subnet) or **`$146.00/month`** (2 AZs).
- **Active Client Connections:** ~`$0.05/hour` per connected developer session.
- **Note:** **Not covered by AWS Free Tier** — billed hourly as long as the subnet association exists, even when idle.

---

## 2. Option D — AWS Systems Manager (SSM) Session Manager Port Forwarding (Low-Cost Private Alternative)

If you move `resqx-db` to private subnets (`PubliclyAccessible = false`) and want to avoid the `$73+/month` Client VPN cost:

1. Deploy a minimal **Amazon Linux 2023 `t4g.nano` EC2 bastion** in `vpc-082253a0f65b3e88e` with:
   - IAM Instance Profile containing `AmazonSSMManagedInstanceCore`.
   - Security Group `resqx-ssm-bastion-sg`: **Zero inbound ports open** (outbound HTTPS `443` to AWS SSM endpoints + outbound TCP `5432` to `sg-095a9a57b7cbebb79`).
   - Add additive rule on `sg-095a9a57b7cbebb79`: TCP `5432` from `resqx-ssm-bastion-sg`.
2. Developers start a local encrypted port-forwarding tunnel with the AWS Session Manager plugin:
   ```powershell
   aws ssm start-session `
     --region ap-south-1 `
     --target <BASTION_INSTANCE_ID> `
     --document-name AWS-StartPortForwardingSessionToRemoteHost `
     --parameters '{"host":["resqx-db.clqmo40ma27d.ap-south-1.rds.amazonaws.com"],"portNumber":["5432"],"localPortNumber":["5432"]}'
   ```
3. **Estimated Cost:** ~`$3.50–$5.00/month` (`t4g.nano` on-demand + small `gp3` volume, stoppable when unused), plus `$0` if VPC endpoints are avoided via public subnet outbound-only SG or NAT.
4. **TLS Note:** Connecting to `localhost:5432` through an SSM port forward changes the connection hostname; use `sslmode=verify-ca` with `global-bundle.pem` for local tunnels, whereas direct RDS connections MUST use `sslmode=verify-full`.

