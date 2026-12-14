#!/usr/bin/env bash
# 回滚：停单元 + 摘 nginx server block + reload。不删数据（--purge 才删 /srv/lotmi 与 /etc/lotmi）。
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "需要 root 运行" >&2
  exit 1
fi

NGINX_CONF_DIR="${NGINX_CONF_DIR:-/etc/nginx/conf.d}"
NGINX_CONF_DST="${NGINX_CONF_DIR}/lotmi-publish.conf"

echo "==> 停发布 worker（先停写，再停页面）"
systemctl disable --now lotmi-publisher.service || true
systemctl disable --now lotmi-api.service || true

echo "==> 摘 nginx server block"
rm -f "${NGINX_CONF_DST}"
if nginx -t; then
  if systemctl list-unit-files nginx.service 2>/dev/null | grep -q 'nginx.service'; then
    systemctl reload nginx
  elif [[ -x /etc/init.d/nginx ]]; then
    /etc/init.d/nginx reload
  else
    nginx -s reload
  fi
else
  echo "nginx -t 失败，未 reload，请人工检查" >&2
  exit 1
fi

echo "==> 校验端口已释放"
ss -tlnp | grep -E ':(18100|8090)\b' || echo "18100/8090 已无监听"

if [[ "${1:-}" == "--purge" ]]; then
  echo "==> 删除 /srv/lotmi 与 /etc/lotmi（不可恢复）"
  rm -rf /srv/lotmi /etc/lotmi
  rm -f /etc/systemd/system/lotmi-api.service /etc/systemd/system/lotmi-publisher.service
  systemctl daemon-reload
fi

echo "回滚完成。线上已创建的商品需在 Lotmi 后台人工下架（API 删除不在本次范围）。"
