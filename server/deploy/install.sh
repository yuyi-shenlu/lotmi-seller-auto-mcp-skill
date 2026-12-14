#!/usr/bin/env bash
# 安装 Lotmi 上品发布服务。必须由人类在确认后以 root 执行；本脚本不会触碰现有站点与服务。
set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "需要 root 运行" >&2
  exit 1
fi

SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
APP_DIR=/srv/lotmi
ETC_DIR=/etc/lotmi
NGINX_CONF_DIR="${NGINX_CONF_DIR:-/etc/nginx/conf.d}"
NGINX_CONF_DST="${NGINX_CONF_DIR}/lotmi-publish.conf"

# 凭证与口令绝不入仓库：env 文件与 htpasswd 必须由人类先在服务器上准备好
if [[ ! -f "${ETC_DIR}/lotmi.env" ]]; then
  echo "缺少 ${ETC_DIR}/lotmi.env（需含 LOTMI_CLIENT_ID / LOTMI_API_KEY / LOTMI_PUBLIC_BASE_URL / PUBLISH_MODE）" >&2
  exit 1
fi
if [[ ! -f "${ETC_DIR}/htpasswd" ]]; then
  echo "缺少 ${ETC_DIR}/htpasswd（用 htpasswd -B 生成强随机口令，见探针 P8）" >&2
  exit 1
fi

# 图片公网基址校验：只校验、不打印值。回环/私有地址会让预检在本机自洽通过，
# 真实提交才暴露 all_image_failed（M3）。值只在本进程内读取，不进日志。
echo "==> 校验 LOTMI_PUBLIC_BASE_URL 是否公网可达（只校验，不打印值）"
if ! python3 - "${ETC_DIR}/lotmi.env" <<'PY'
import ipaddress
import sys
import urllib.parse

path = sys.argv[1]
value = ""
with open(path, encoding="utf-8") as handle:
    for line in handle:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, raw = line.partition("=")
        if key.strip() == "LOTMI_PUBLIC_BASE_URL":
            value = raw.strip().strip('"').strip("'")

if not value:
    print("LOTMI_PUBLIC_BASE_URL 未配置", file=sys.stderr)
    sys.exit(1)

host = (urllib.parse.urlparse(value).hostname or "").strip().lower()
if not host:
    print("LOTMI_PUBLIC_BASE_URL 不是合法 URL", file=sys.stderr)
    sys.exit(1)
if host == "localhost" or host.endswith(".localhost"):
    print("LOTMI_PUBLIC_BASE_URL 指向回环地址，Lotmi 无法下载图片", file=sys.stderr)
    sys.exit(1)
try:
    ip = ipaddress.ip_address(host)
except ValueError:
    sys.exit(0)
if (
    ip.is_loopback
    or ip.is_private
    or ip.is_link_local
    or ip.is_reserved
    or ip.is_unspecified
):
    print("LOTMI_PUBLIC_BASE_URL 指向非公网地址，Lotmi 无法下载图片", file=sys.stderr)
    sys.exit(1)
PY
then
  echo "部署中止：请把 LOTMI_PUBLIC_BASE_URL 改成 Lotmi 可公网访问的地址后重试" >&2
  exit 1
fi

# nginx worker 用户可能是 www（宝塔）或 www-data（标准 Debian）。htpasswd 必须能被该用户读取，
# 否则 Basic Auth 校验失败、反代返回 500。按实际 worker 用户设置 /etc/lotmi 目录属组与 htpasswd 属组。
NGINX_WEB_USER="$(ps -eo user,args | grep '[n]ginx: worker' | awk 'NR==1{print $1}')"
if [[ -z "${NGINX_WEB_USER}" ]]; then
  # worker 未起时按发行版回退：宝塔为 www，其余为 www-data
  if [[ -d /www/server/panel ]]; then NGINX_WEB_USER="www"; else NGINX_WEB_USER="www-data"; fi
fi
echo "==> nginx worker 用户：${NGINX_WEB_USER}（设置 htpasswd 可读性）"
chgrp "${NGINX_WEB_USER}" "${ETC_DIR}" 2>/dev/null || true
chmod 750 "${ETC_DIR}"
chgrp "${NGINX_WEB_USER}" "${ETC_DIR}/htpasswd" 2>/dev/null || true
chmod 640 "${ETC_DIR}/htpasswd"

echo "==> 建目录"
mkdir -p "${APP_DIR}"/{app,data,uploads,inbox,inbox/done,inbox/failed,logs,venv}
chown -R www-data:www-data "${APP_DIR}"

echo "==> 同步应用代码"
rm -rf "${APP_DIR}/app"
cp -r "${SRC_DIR}/app" "${APP_DIR}/app"
cp "${SRC_DIR}/requirements.txt" "${APP_DIR}/requirements.txt"
chown -R www-data:www-data "${APP_DIR}/app"

echo "==> 建 venv 并装依赖"
if [[ ! -x "${APP_DIR}/venv/bin/python" ]]; then
  python3 -m venv "${APP_DIR}/venv"
fi
"${APP_DIR}/venv/bin/pip" install --upgrade pip
"${APP_DIR}/venv/bin/pip" install -r "${APP_DIR}/requirements.txt"

echo "==> 落 nginx server block（先 nginx -t，通过才 reload）"
mkdir -p "${NGINX_CONF_DIR}"
cp "${SRC_DIR}/deploy/nginx-lotmi.conf" "${NGINX_CONF_DST}"
if ! nginx -t; then
  echo "nginx -t 失败，已回退：${NGINX_CONF_DST}" >&2
  rm -f "${NGINX_CONF_DST}"
  exit 1
fi
# 宝塔等环境用 init.d 管理 nginx，无 nginx.service systemd 单元；按可用性选择 reload 方式
if systemctl list-unit-files nginx.service 2>/dev/null | grep -q 'nginx.service'; then
  systemctl reload nginx
elif [[ -x /etc/init.d/nginx ]]; then
  /etc/init.d/nginx reload
else
  nginx -s reload
fi

echo "==> 装 systemd 单元"
cp "${SRC_DIR}/deploy/lotmi-api.service" /etc/systemd/system/lotmi-api.service
cp "${SRC_DIR}/deploy/lotmi-publisher.service" /etc/systemd/system/lotmi-publisher.service
systemctl daemon-reload
systemctl enable --now lotmi-api.service
systemctl enable --now lotmi-publisher.service

echo "==> 自检"
systemctl --no-pager --full status lotmi-api.service lotmi-publisher.service || true
curl -fsS -o /dev/null -w 'healthz(本机) %{http_code}\n' http://127.0.0.1:18100/healthz

echo "完成。请按架构 §9 跑 P6（部署前后现有站点对比）与 P8（口令/限流三态验证）。"
