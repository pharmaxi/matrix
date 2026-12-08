"""
PharmaIntel 告警系统

特性：
- 多渠道告警通知（邮件、Webhook、Slack、钉钉）
- 告警级别管理（INFO/WARNING/ERROR/CRITICAL）
- 告警规则引擎
- 告警静默和升级机制
- 告警历史记录和统计
"""

import asyncio
import time
import json
import smtplib
import logging
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional, Dict, List, Any, Callable
from dataclasses import dataclass, field
from enum import Enum
from datetime import datetime, timedelta
from collections import defaultdict
import httpx

logger = logging.getLogger(__name__)


class AlertLevel(Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AlertStatus(Enum):
    PENDING = "pending"
    FIRING = "firing"
    RESOLVED = "resolved"
    SILENCED = "silenced"


@dataclass
class Alert:
    id: str
    name: str
    level: AlertLevel
    message: str
    source: str
    labels: Dict[str, str] = field(default_factory=dict)
    annotations: Dict[str, str] = field(default_factory=dict)
    status: AlertStatus = AlertStatus.PENDING
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    fired_at: Optional[float] = None
    resolved_at: Optional[float] = None
    silenced_until: Optional[float] = None
    escalation_level: int = 0
    notification_sent: bool = False
    value: Optional[float] = None
    threshold: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "level": self.level.value,
            "message": self.message,
            "source": self.source,
            "labels": self.labels,
            "annotations": self.annotations,
            "status": self.status.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "fired_at": self.fired_at,
            "resolved_at": self.resolved_at,
            "silenced_until": self.silenced_until,
            "escalation_level": self.escalation_level,
            "notification_sent": self.notification_sent,
            "value": self.value,
            "threshold": self.threshold,
        }


@dataclass
class AlertRule:
    name: str
    description: str
    condition: Callable[[Dict[str, Any]], bool]
    level: AlertLevel
    source: str
    threshold: Optional[float] = None
    duration: int = 0
    labels: Dict[str, str] = field(default_factory=dict)
    annotations: Dict[str, str] = field(default_factory=dict)
    enabled: bool = True
    cooldown: int = 300
    escalation_policy: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "level": self.level.value,
            "source": self.source,
            "threshold": self.threshold,
            "duration": self.duration,
            "labels": self.labels,
            "annotations": self.annotations,
            "enabled": self.enabled,
            "cooldown": self.cooldown,
            "escalation_policy": self.escalation_policy,
        }


class AlertChannel:
    def __init__(self, name: str, enabled: bool = True):
        self.name = name
        self.enabled = enabled

    async def send(self, alert: Alert) -> bool:
        raise NotImplementedError

    def is_enabled(self) -> bool:
        return self.enabled


class EmailChannel(AlertChannel):
    def __init__(
        self,
        smtp_host: str,
        smtp_port: int,
        smtp_user: str,
        smtp_password: str,
        recipients: List[str],
        from_addr: Optional[str] = None,
        enabled: bool = True,
    ):
        super().__init__("email", enabled)
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.smtp_user = smtp_user
        self.smtp_password = smtp_password
        self.recipients = recipients
        self.from_addr = from_addr or smtp_user

    async def send(self, alert: Alert) -> bool:
        if not self.is_enabled():
            return False

        try:
            subject = f"[{alert.level.value.upper()}] {alert.name}"
            body = self._format_email_body(alert)

            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = self.from_addr
            msg["To"] = ", ".join(self.recipients)

            text_part = MIMEText(body, "plain", "utf-8")
            msg.attach(text_part)

            await asyncio.to_thread(self._send_email, msg)

            logger.info(f"Email alert sent: {alert.name} to {self.recipients}")
            return True
        except Exception as e:
            logger.error(f"Failed to send email alert: {e}")
            return False

    def _send_email(self, msg: MIMEMultipart):
        with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
            server.starttls()
            server.login(self.smtp_user, self.smtp_password)
            server.sendmail(self.from_addr, self.recipients, msg.as_string())

    def _format_email_body(self, alert: Alert) -> str:
        lines = [
            f"告警名称: {alert.name}",
            f"告警级别: {alert.level.value.upper()}",
            f"告警状态: {alert.status.value}",
            f"告警来源: {alert.source}",
            f"告警消息: {alert.message}",
            "",
            f"创建时间: {datetime.fromtimestamp(alert.created_at).isoformat()}",
        ]

        if alert.value is not None:
            lines.append(f"当前值: {alert.value}")
        if alert.threshold is not None:
            lines.append(f"阈值: {alert.threshold}")

        if alert.labels:
            lines.append("")
            lines.append("标签:")
            for k, v in alert.labels.items():
                lines.append(f"  {k}: {v}")

        if alert.annotations:
            lines.append("")
            lines.append("注解:")
            for k, v in alert.annotations.items():
                lines.append(f"  {k}: {v}")

        return "\n".join(lines)


class WebhookChannel(AlertChannel):
    def __init__(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        timeout: int = 10,
        enabled: bool = True,
    ):
        super().__init__("webhook", enabled)
        self.url = url
        self.headers = headers or {}
        self.timeout = timeout

    async def send(self, alert: Alert) -> bool:
        if not self.is_enabled():
            return False

        try:
            payload = {
                "alert": alert.to_dict(),
                "timestamp": time.time(),
                "event": "alert",
            }

            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.url,
                    json=payload,
                    headers=self.headers,
                )

            if response.status_code >= 200 and response.status_code < 300:
                logger.info(f"Webhook alert sent: {alert.name} to {self.url}")
                return True
            else:
                logger.error(
                    f"Webhook alert failed: {response.status_code} - {response.text}"
                )
                return False
        except Exception as e:
            logger.error(f"Failed to send webhook alert: {e}")
            return False


class SlackChannel(AlertChannel):
    def __init__(self, webhook_url: str, channel: Optional[str] = None, enabled: bool = True):
        super().__init__("slack", enabled)
        self.webhook_url = webhook_url
        self.channel = channel

    async def send(self, alert: Alert) -> bool:
        if not self.is_enabled():
            return False

        try:
            color_map = {
                AlertLevel.INFO: "#36a64f",
                AlertLevel.WARNING: "#ff9900",
                AlertLevel.ERROR: "#ff0000",
                AlertLevel.CRITICAL: "#990000",
            }

            payload = {
                "attachments": [
                    {
                        "color": color_map.get(alert.level, "#808080"),
                        "title": f"[{alert.level.value.upper()}] {alert.name}",
                        "text": alert.message,
                        "fields": [
                            {"title": "来源", "value": alert.source, "short": True},
                            {"title": "状态", "value": alert.status.value, "short": True},
                        ],
                        "footer": "PharmaIntel Alert System",
                        "ts": int(alert.created_at),
                    }
                ]
            }

            if self.channel:
                payload["channel"] = self.channel

            if alert.value is not None:
                payload["attachments"][0]["fields"].append(
                    {"title": "当前值", "value": str(alert.value), "short": True}
                )
            if alert.threshold is not None:
                payload["attachments"][0]["fields"].append(
                    {"title": "阈值", "value": str(alert.threshold), "short": True}
                )

            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(self.webhook_url, json=payload)

            if response.status_code == 200:
                logger.info(f"Slack alert sent: {alert.name}")
                return True
            else:
                logger.error(f"Slack alert failed: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f"Failed to send Slack alert: {e}")
            return False


class DingTalkChannel(AlertChannel):
    def __init__(self, webhook_url: str, secret: Optional[str] = None, enabled: bool = True):
        super().__init__("dingtalk", enabled)
        self.webhook_url = webhook_url
        self.secret = secret

    async def send(self, alert: Alert) -> bool:
        if not self.is_enabled():
            return False

        try:
            import hmac
            import hashlib
            import base64
            import urllib.parse

            url = self.webhook_url
            if self.secret:
                timestamp = str(round(time.time() * 1000))
                string_to_sign = f"{timestamp}\n{self.secret}"
                hmac_code = hmac.new(
                    self.secret.encode("utf-8"),
                    string_to_sign.encode("utf-8"),
                    digestmod=hashlib.sha256,
                ).digest()
                sign = urllib.parse.quote_plus(base64.b64encode(hmac_code))
                url = f"{self.webhook_url}&timestamp={timestamp}&sign={sign}"

            level_emoji = {
                AlertLevel.INFO: "ℹ️",
                AlertLevel.WARNING: "⚠️",
                AlertLevel.ERROR: "❌",
                AlertLevel.CRITICAL: "🔥",
            }

            payload = {
                "msgtype": "markdown",
                "markdown": {
                    "title": f"[{alert.level.value.upper()}] {alert.name}",
                    "text": "\n".join([
                        f"### {level_emoji.get(alert.level, '📢')} {alert.name}",
                        f"**级别**: {alert.level.value.upper()}",
                        f"**状态**: {alert.status.value}",
                        f"**来源**: {alert.source}",
                        f"**消息**: {alert.message}",
                        f"**时间**: {datetime.fromtimestamp(alert.created_at).strftime('%Y-%m-%d %H:%M:%S')}",
                    ])
                }
            }

            async with httpx.AsyncClient(timeout=10) as client:
                response = await client.post(url, json=payload)

            result = response.json()
            if result.get("errcode") == 0:
                logger.info(f"DingTalk alert sent: {alert.name}")
                return True
            else:
                logger.error(f"DingTalk alert failed: {result}")
                return False
        except Exception as e:
            logger.error(f"Failed to send DingTalk alert: {e}")
            return False


class AlertRuleEngine:
    def __init__(self):
        self.rules: Dict[str, AlertRule] = {}
        self.rule_states: Dict[str, Dict[str, Any]] = defaultdict(dict)

    def add_rule(self, rule: AlertRule):
        self.rules[rule.name] = rule
        logger.info(f"Alert rule added: {rule.name}")

    def remove_rule(self, rule_name: str):
        if rule_name in self.rules:
            del self.rules[rule_name]
            if rule_name in self.rule_states:
                del self.rule_states[rule_name]
            logger.info(f"Alert rule removed: {rule_name}")

    def evaluate(self, metrics: Dict[str, Any]) -> List[Alert]:
        alerts = []
        current_time = time.time()

        for rule_name, rule in self.rules.items():
            if not rule.enabled:
                continue

            state = self.rule_states[rule_name]
            last_triggered = state.get("last_triggered", 0)

            if current_time - last_triggered < rule.cooldown:
                continue

            try:
                is_triggered = rule.condition(metrics)

                if is_triggered:
                    state["trigger_count"] = state.get("trigger_count", 0) + 1
                    state["first_triggered"] = state.get("first_triggered", current_time)

                    if rule.duration == 0 or (
                        current_time - state["first_triggered"] >= rule.duration
                    ):
                        alert = Alert(
                            id=f"{rule_name}_{int(current_time)}",
                            name=rule.name,
                            level=rule.level,
                            message=self._generate_message(rule, metrics),
                            source=rule.source,
                            labels=rule.labels.copy(),
                            annotations=rule.annotations.copy(),
                            status=AlertStatus.FIRING,
                            fired_at=current_time,
                            threshold=rule.threshold,
                        )
                        alerts.append(alert)
                        state["last_triggered"] = current_time
                else:
                    state["trigger_count"] = 0
                    state["first_triggered"] = None

            except Exception as e:
                logger.error(f"Error evaluating rule {rule_name}: {e}")

        return alerts

    def _generate_message(self, rule: AlertRule, metrics: Dict[str, Any]) -> str:
        return rule.description


class AlertManager:
    def __init__(self):
        self.channels: Dict[str, AlertChannel] = {}
        self.rules: AlertRuleEngine = AlertRuleEngine()
        self.alerts: Dict[str, Alert] = {}
        self.alert_history: List[Alert] = []
        self.silences: Dict[str, Dict[str, Any]] = {}
        self.escalation_policies: Dict[str, Dict[str, Any]] = {}
        self.max_history_size = 1000
        self._initialized = False

    def init(
        self,
        email_config: Optional[Dict[str, Any]] = None,
        webhook_config: Optional[Dict[str, Any]] = None,
        slack_config: Optional[Dict[str, Any]] = None,
        dingtalk_config: Optional[Dict[str, Any]] = None,
    ):
        if email_config and email_config.get("enabled"):
            self.add_channel("email", EmailChannel(
                smtp_host=email_config.get("smtp_host", ""),
                smtp_port=email_config.get("smtp_port", 587),
                smtp_user=email_config.get("smtp_user", ""),
                smtp_password=email_config.get("smtp_password", ""),
                recipients=email_config.get("recipients", []),
                from_addr=email_config.get("from_addr"),
                enabled=True,
            ))

        if webhook_config and webhook_config.get("enabled"):
            self.add_channel("webhook", WebhookChannel(
                url=webhook_config.get("url", ""),
                headers=webhook_config.get("headers"),
                timeout=webhook_config.get("timeout", 10),
                enabled=True,
            ))

        if slack_config and slack_config.get("enabled"):
            self.add_channel("slack", SlackChannel(
                webhook_url=slack_config.get("webhook_url", ""),
                channel=slack_config.get("channel"),
                enabled=True,
            ))

        if dingtalk_config and dingtalk_config.get("enabled"):
            self.add_channel("dingtalk", DingTalkChannel(
                webhook_url=dingtalk_config.get("webhook_url", ""),
                secret=dingtalk_config.get("secret"),
                enabled=True,
            ))

        self._setup_default_rules()
        self._initialized = True
        logger.info("AlertManager initialized")

    def add_channel(self, name: str, channel: AlertChannel):
        self.channels[name] = channel
        logger.info(f"Alert channel added: {name}")

    def remove_channel(self, name: str):
        if name in self.channels:
            del self.channels[name]
            logger.info(f"Alert channel removed: {name}")

    def add_rule(self, rule: AlertRule):
        self.rules.add_rule(rule)

    def remove_rule(self, rule_name: str):
        self.rules.remove_rule(rule_name)

    def _setup_default_rules(self):
        def check_health_failure(metrics: Dict[str, Any]) -> bool:
            return not metrics.get("health_status", True)

        def check_high_error_rate(metrics: Dict[str, Any]) -> bool:
            error_rate = metrics.get("error_rate", 0)
            threshold = metrics.get("error_rate_threshold", 0.1)
            return error_rate > threshold

        def check_high_response_time(metrics: Dict[str, Any]) -> bool:
            response_time = metrics.get("avg_response_time", 0)
            threshold = metrics.get("response_time_threshold", 2.0)
            return response_time > threshold

        def check_low_cache_hit_rate(metrics: Dict[str, Any]) -> bool:
            hit_rate = metrics.get("cache_hit_rate", 1.0)
            threshold = metrics.get("cache_hit_rate_threshold", 0.5)
            return hit_rate < threshold

        def check_high_memory_usage(metrics: Dict[str, Any]) -> bool:
            memory_percent = metrics.get("memory_percent", 0)
            threshold = metrics.get("memory_threshold", 90)
            return memory_percent > threshold

        def check_disk_space_low(metrics: Dict[str, Any]) -> bool:
            disk_percent = metrics.get("disk_percent", 0)
            threshold = metrics.get("disk_threshold", 90)
            return disk_percent > threshold

        def check_circuit_breaker_open(metrics: Dict[str, Any]) -> bool:
            return metrics.get("circuit_breaker_open", False)

        default_rules = [
            AlertRule(
                name="service_health_check_failed",
                description="服务健康检查失败",
                condition=check_health_failure,
                level=AlertLevel.CRITICAL,
                source="health_check",
                duration=30,
                cooldown=300,
                labels={"severity": "critical"},
            ),
            AlertRule(
                name="high_error_rate",
                description="错误率过高",
                condition=check_high_error_rate,
                level=AlertLevel.ERROR,
                source="metrics",
                threshold=0.1,
                duration=60,
                cooldown=300,
                labels={"severity": "high"},
            ),
            AlertRule(
                name="high_response_time",
                description="响应时间过长",
                condition=check_high_response_time,
                level=AlertLevel.WARNING,
                source="metrics",
                threshold=2.0,
                duration=60,
                cooldown=300,
                labels={"severity": "medium"},
            ),
            AlertRule(
                name="low_cache_hit_rate",
                description="缓存命中率过低",
                condition=check_low_cache_hit_rate,
                level=AlertLevel.WARNING,
                source="cache",
                threshold=0.5,
                duration=120,
                cooldown=600,
                labels={"severity": "low"},
            ),
            AlertRule(
                name="high_memory_usage",
                description="内存使用率过高",
                condition=check_high_memory_usage,
                level=AlertLevel.ERROR,
                source="system",
                threshold=90,
                duration=60,
                cooldown=300,
                labels={"severity": "high"},
            ),
            AlertRule(
                name="disk_space_low",
                description="磁盘空间不足",
                condition=check_disk_space_low,
                level=AlertLevel.ERROR,
                source="system",
                threshold=90,
                duration=60,
                cooldown=600,
                labels={"severity": "high"},
            ),
            AlertRule(
                name="circuit_breaker_open",
                description="熔断器已打开",
                condition=check_circuit_breaker_open,
                level=AlertLevel.ERROR,
                source="circuit_breaker",
                duration=0,
                cooldown=60,
                labels={"severity": "high"},
            ),
        ]

        for rule in default_rules:
            self.add_rule(rule)

    async def evaluate_and_notify(self, metrics: Dict[str, Any]) -> List[Alert]:
        if not self._initialized:
            return []

        alerts = self.rules.evaluate(metrics)

        for alert in alerts:
            await self._process_alert(alert)

        return alerts

    async def _process_alert(self, alert: Alert):
        if alert.id in self.alerts:
            return

        self.alerts[alert.id] = alert
        self._add_to_history(alert)

        if self._is_silenced(alert):
            alert.status = AlertStatus.SILENCED
            logger.info(f"Alert silenced: {alert.name}")
            return

        await self._send_notifications(alert)

        if alert.escalation_policy:
            await self._check_escalation(alert)

    async def _send_notifications(self, alert: Alert):
        tasks = []
        for channel_name, channel in self.channels.items():
            if channel.is_enabled():
                tasks.append(channel.send(alert))

        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            success_count = sum(1 for r in results if r is True)
            alert.notification_sent = success_count > 0
            logger.info(
                f"Alert notifications sent: {success_count}/{len(tasks)} channels"
            )

    def _is_silenced(self, alert: Alert) -> bool:
        current_time = time.time()
        for silence_id, silence in self.silences.items():
            if silence.get("expires_at", 0) < current_time:
                continue

            matchers = silence.get("matchers", [])
            for matcher in matchers:
                label_name = matcher.get("name")
                label_value = matcher.get("value")
                is_regex = matcher.get("is_regex", False)

                alert_value = alert.labels.get(label_name)
                if alert_value is None:
                    continue

                if is_regex:
                    import re
                    if not re.match(label_value, alert_value):
                        continue
                else:
                    if alert_value != label_value:
                        continue

            return True

        return False

    async def _check_escalation(self, alert: Alert):
        policy = self.escalation_policies.get(alert.escalation_policy)
        if not policy:
            return

        escalation_levels = policy.get("levels", [])
        current_level = alert.escalation_level

        if current_level < len(escalation_levels) - 1:
            wait_time = escalation_levels[current_level].get("wait_time", 300)
            await asyncio.sleep(wait_time)

            if alert.status == AlertStatus.FIRING:
                alert.escalation_level = current_level + 1
                alert.updated_at = time.time()
                await self._send_notifications(alert)
                logger.info(
                    f"Alert escalated to level {alert.escalation_level}: {alert.name}"
                )

    def _add_to_history(self, alert: Alert):
        self.alert_history.append(alert)
        if len(self.alert_history) > self.max_history_size:
            self.alert_history = self.alert_history[-self.max_history_size :]

    def create_silence(
        self,
        matchers: List[Dict[str, Any]],
        duration: int,
        created_by: str,
        comment: Optional[str] = None,
    ) -> str:
        import uuid
        silence_id = str(uuid.uuid4())[:8]
        self.silences[silence_id] = {
            "id": silence_id,
            "matchers": matchers,
            "created_at": time.time(),
            "expires_at": time.time() + duration,
            "created_by": created_by,
            "comment": comment,
        }
        logger.info(f"Silence created: {silence_id}")
        return silence_id

    def delete_silence(self, silence_id: str) -> bool:
        if silence_id in self.silences:
            del self.silences[silence_id]
            logger.info(f"Silence deleted: {silence_id}")
            return True
        return False

    def resolve_alert(self, alert_id: str) -> bool:
        if alert_id in self.alerts:
            alert = self.alerts[alert_id]
            alert.status = AlertStatus.RESOLVED
            alert.resolved_at = time.time()
            alert.updated_at = time.time()
            logger.info(f"Alert resolved: {alert_id}")
            return True
        return False

    def get_alerts(
        self,
        status: Optional[AlertStatus] = None,
        level: Optional[AlertLevel] = None,
        source: Optional[str] = None,
        limit: int = 100,
    ) -> List[Alert]:
        alerts = list(self.alerts.values())

        if status:
            alerts = [a for a in alerts if a.status == status]
        if level:
            alerts = [a for a in alerts if a.level == level]
        if source:
            alerts = [a for a in alerts if a.source == source]

        alerts.sort(key=lambda a: a.created_at, reverse=True)
        return alerts[:limit]

    def get_alert_history(
        self,
        level: Optional[AlertLevel] = None,
        source: Optional[str] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: int = 100,
    ) -> List[Alert]:
        alerts = self.alert_history

        if level:
            alerts = [a for a in alerts if a.level == level]
        if source:
            alerts = [a for a in alerts if a.source == source]
        if start_time:
            alerts = [a for a in alerts if a.created_at >= start_time]
        if end_time:
            alerts = [a for a in alerts if a.created_at <= end_time]

        alerts = list(alerts)
        alerts.sort(key=lambda a: a.created_at, reverse=True)
        return alerts[:limit]

    def get_stats(self) -> Dict[str, Any]:
        current_time = time.time()
        active_alerts = [a for a in self.alerts.values() if a.status == AlertStatus.FIRING]

        stats = {
            "total_alerts": len(self.alerts),
            "active_alerts": len(active_alerts),
            "alerts_by_level": defaultdict(int),
            "alerts_by_source": defaultdict(int),
            "alerts_by_status": defaultdict(int),
            "active_silences": len([
                s for s in self.silences.values()
                if s.get("expires_at", 0) > current_time
            ]),
            "channels": {
                name: channel.is_enabled()
                for name, channel in self.channels.items()
            },
            "rules": {
                name: rule.to_dict()
                for name, rule in self.rules.rules.items()
            },
        }

        for alert in self.alerts.values():
            stats["alerts_by_level"][alert.level.value] += 1
            stats["alerts_by_source"][alert.source] += 1
            stats["alerts_by_status"][alert.status.value] += 1

        stats["alerts_by_level"] = dict(stats["alerts_by_level"])
        stats["alerts_by_source"] = dict(stats["alerts_by_source"])
        stats["alerts_by_status"] = dict(stats["alerts_by_status"])

        return stats

    def add_escalation_policy(
        self,
        name: str,
        levels: List[Dict[str, Any]],
    ):
        self.escalation_policies[name] = {
            "name": name,
            "levels": levels,
        }
        logger.info(f"Escalation policy added: {name}")


_alert_manager: Optional[AlertManager] = None


def init_alerting(
    email_config: Optional[Dict[str, Any]] = None,
    webhook_config: Optional[Dict[str, Any]] = None,
    slack_config: Optional[Dict[str, Any]] = None,
    dingtalk_config: Optional[Dict[str, Any]] = None,
):
    global _alert_manager
    _alert_manager = AlertManager()
    _alert_manager.init(
        email_config=email_config,
        webhook_config=webhook_config,
        slack_config=slack_config,
        dingtalk_config=dingtalk_config,
    )


def get_alert_manager() -> Optional[AlertManager]:
    return _alert_manager


async def send_alert(
    name: str,
    level: AlertLevel,
    message: str,
    source: str,
    labels: Optional[Dict[str, str]] = None,
    annotations: Optional[Dict[str, str]] = None,
    value: Optional[float] = None,
    threshold: Optional[float] = None,
) -> Optional[Alert]:
    if _alert_manager is None:
        logger.warning("AlertManager not initialized")
        return None

    alert = Alert(
        id=f"{name}_{int(time.time())}",
        name=name,
        level=level,
        message=message,
        source=source,
        labels=labels or {},
        annotations=annotations or {},
        status=AlertStatus.FIRING,
        fired_at=time.time(),
        value=value,
        threshold=threshold,
    )

    await _alert_manager._process_alert(alert)
    return alert
