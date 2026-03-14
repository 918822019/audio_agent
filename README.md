# Reverse Proxy 独立目录说明

本目录用于存放“与 audio_agent 业务代码无直接关系”的反向代理配置与脚本，
避免与主项目源码混放在根目录。

## 建议放入的文件（示例）

- Nginx 配置：
  - `nginx.conf`
  - `conf.d/*.conf`
- Caddy 配置：
  - `Caddyfile`
- Traefik 配置：
  - `traefik.yml`
  - `dynamic/*.yml`
- 反代容器编排：
  - `docker-compose.proxy.yml`
- TLS / 证书脚本（如有）：
  - `scripts/*.sh`

## 建议目录结构

infra/reverse_proxy/
- README.md
- nginx/
  - nginx.conf
  - conf.d/
- caddy/
  - Caddyfile
- traefik/
  - traefik.yml
- scripts/

## 迁移建议

1. 先将当前根目录中的反代文件复制到本目录并验证可用。
2. 验证通过后再删除根目录中的重复文件，避免中断服务。
3. 在项目主 README 中补充“反代配置位置”说明，减少协作歧义。
