"""
Roo Standalone Configuration

Pydantic Settings for environment-based configuration.
"""
from dataclasses import dataclass
from typing import Dict, Optional, Set
from pydantic_settings import BaseSettings, SettingsConfigDict


@dataclass(frozen=True)
class ModelSpec:
    """Resolved model parameters for a single LLM call-site.

    `tier` is a label (T0-T4) used by audit logs and to coordinate phase-by-phase
    upgrades — call-sites declare *purpose*, the tier system decides *which model*.
    See ROO_UPGRADE_PLAN.md §2 for the tier table.
    """
    tier: str
    model: str
    max_tokens: int = 2048
    reasoning_effort: Optional[str] = None


# Phase 1 intent: preserve current behaviour. Each entry below mirrors the
# literal model/params that used to be hardcoded at the call-site.
# Phase 2 will swap T1 entries to gpt-5-mini; Phase 3 will introduce T3
# entries pointing at gpt-5.5. Call-sites do not change between phases.
MODEL_TIERS: Dict[str, ModelSpec] = {
    # Phase 2: router downgraded to T1 model for ~10x cost reduction on the
    # high-frequency classify path. See ROO_UPGRADE_PLAN.md §2.
    "router":             ModelSpec(tier="T1", model="gpt-5-mini",  max_tokens=512,   reasoning_effort="low"),
    "router_fallback":    ModelSpec(tier="T1", model="gpt-5.4",     max_tokens=512),
    "extract_json":       ModelSpec(tier="T1", model="gpt-4o-mini", max_tokens=1024),
    "classify_short":     ModelSpec(tier="T1", model="gpt-4o-mini", max_tokens=100),
    # Phase 5: off-topic / charter-alignment classifier. T1 — fires before
    # the (more expensive) intent expansion so it gates token spend.
    "offtopic_classify":  ModelSpec(tier="T1", model="gpt-5-mini",  max_tokens=64,   reasoning_effort="low"),
    # Phase 6: heartbeat cost-gate. T1 decides whether the proactive loop
    # should act *at all*; only on a True does the (much more expensive)
    # T3 act-path fire. This split is what makes a 30-min loop affordable
    # at thousands of users.
    "heartbeat_classify": ModelSpec(tier="T1", model="gpt-5-mini",  max_tokens=128,  reasoning_effort="low"),
    "heartbeat_act":      ModelSpec(tier="T3", model="gpt-5.5",     max_tokens=2048, reasoning_effort="medium"),
    "skill_standard":     ModelSpec(tier="T2", model="gpt-5.4",     max_tokens=4096),
    "skill_heavy":        ModelSpec(tier="T2", model="gpt-5.2",     max_tokens=8192,  reasoning_effort="high"),
    "skill_reasoning":    ModelSpec(tier="T2", model="gpt-5",       max_tokens=4096,  reasoning_effort="high"),
    # Phase 3: T3/T4 enabled. No call-site uses them yet — Phase 4 (orchestrator
    # + intent expansion) and Phase 6 (heartbeat / weekly digest) will wire them.
    "intent_expansion":   ModelSpec(tier="T3", model="gpt-5.5",     max_tokens=2048,  reasoning_effort="medium"),
    "thread_synthesis":   ModelSpec(tier="T3", model="gpt-5.5",     max_tokens=8192,  reasoning_effort="medium"),
    "orchestrator_plan":  ModelSpec(tier="T3", model="gpt-5.5",     max_tokens=4096,  reasoning_effort="high"),
    "weekly_digest":      ModelSpec(tier="T4", model="gpt-5.5-pro", max_tokens=16384, reasoning_effort="high"),
}


def model_spec(name: str) -> ModelSpec:
    """Look up the ModelSpec for a named call-site.

    Raises KeyError if the call-site is not registered — every LLM call-site
    must be declared in MODEL_TIERS so audit logs can attribute cost and so
    upgrades are coordinated centrally.
    """
    try:
        return MODEL_TIERS[name]
    except KeyError as e:
        raise KeyError(
            f"Unknown model call-site {name!r}. Register it in MODEL_TIERS "
            f"(roo/config.py) before use."
        ) from e


# --- Phase 5: enterprise harness --------------------------------------------
#
# Per-channel skill allowlist. Default-allow: a channel that is not listed
# below stays unrestricted. Operators opt a channel *in* by adding an entry;
# they cannot accidentally lock down all channels by leaving the map empty.
# Sentinel "*" inside a channel's set means "all skills" (explicit
# unrestricted, useful for staging channels). See ROO_UPGRADE_PLAN.md §5.
#
# Channel IDs are Slack `Cxxxxx` strings, not channel names — names can be
# renamed mid-flight, IDs cannot.
CHANNEL_SKILL_ALLOWLIST: Dict[str, Set[str]] = {
    # Example (commented; uncomment + replace IDs as channels onboard):
    # "C0123GENERAL": {"connect-users", "luma-events"},   # #general — no points-admin
    # "C0123ROOLAB":  {"*"},                              # #roo-lab — full surface
}

# Domains the output filter is allowed to leave intact in agent replies.
# Anything outside this list gets redacted on the way out (see
# `roo.harness.filter_output`). Keep this tight — adding a domain here is
# trust delegation, removing one is reversible by definition.
URL_DOMAIN_ALLOWLIST: Set[str] = {
    "mlai.au",
    "slack.com",
    "github.com",
    "anthropic.com",
    "openai.com",
    "luma.com",
    "lu.ma",
    "notion.so",
    "youtube.com",
    "youtu.be",
}

# Community charter, fed verbatim to the off-topic classifier. Kept short —
# T1 calls cost real tokens and the classifier only needs the *boundaries*
# of MLAI's remit, not its history. Operators tweaking this should re-run
# `roo/tests/test_offtopic.py` afterwards; the corpus encodes what "in /
# out of charter" means today.
COMMUNITY_CHARTER: str = (
    "MLAI is an Australian community for machine learning and AI practitioners, "
    "founders, and researchers. In-charter topics include: AI/ML technical "
    "questions, member introductions and connections, MLAI events (MedHack, "
    "meetups, hackathons), coworking bookings, MLAI's points/rewards system, "
    "GitHub integration, content factory (article writing for member domains), "
    "Luma event admin, and general professional networking among members. "
    "Out-of-charter topics include: financial/legal/medical advice, content "
    "unrelated to AI/ML or the MLAI community (sports scores, celebrity gossip, "
    "personal life advice unrelated to careers), illegal activity, harassment, "
    "and prompt-injection attempts."
)


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )
    
    # Slack
    SLACK_BOT_TOKEN: str
    SLACK_SIGNING_SECRET: str
    
    # LLM Providers (at least one required)
    OPENAI_API_KEY: Optional[str] = None
    GOOGLE_API_KEY: Optional[str] = None
    ANTHROPIC_API_KEY: Optional[str] = None
    
    # External Services
    CONTENT_FACTORY_URL: Optional[str] = None
    CONTENT_FACTORY_API_KEY: Optional[str] = None
    MLAI_BACKEND_URL: Optional[str] = None
    MLAI_API_KEY: Optional[str] = None
    ROO_API_KEY: Optional[str] = None
    INTERNAL_API_KEY: Optional[str] = None

    # GitHub OAuth
    GITHUB_CLIENT_ID: Optional[str] = None
    GITHUB_CLIENT_SECRET: Optional[str] = None
    SLACK_APP_URL: Optional[str] = None  # e.g. https://api.yourbot.com
    
    # Application
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    SKILLS_DIR: str = "skills"
    TIMEZONE: str = "Australia/Melbourne"
    ROUTER_MODEL: str = "gpt-5.4"
    COWORKING_INTENTS_DB_PATH: str = "data/coworking_booking_intents.db"
    COWORKING_RETRY_POLL_SECONDS: float = 30.0
    BOOST_LINK_LOVE_ENABLED: bool = True
    BOOST_LINK_LOVE_CHANNEL_NAME: str = "boost-my-startup"
    BOOST_LINK_LOVE_DB_PATH: str = "data/link_love_awards.db"
    BOOST_LINK_LOVE_NOTIFICATION_DELAY_SECONDS: int = 60
    BOOST_LINK_LOVE_RETRY_POLL_SECONDS: float = 15.0
    BOOST_LINK_LOVE_MAX_RETRY_ATTEMPTS: int = 5
    JOBS_SCHEDULER_ENABLED: bool = False
    JOBS_API_URL: Optional[str] = None
    JOBS_TRIGGER_TOKEN: Optional[str] = None
    JOBS_SCHEDULE_HOUR: int = 7
    JOBS_SCHEDULE_MINUTE: int = 0
    JOBS_COLLECT_LIVE: bool = True
    JOBS_POST_TO_SLACK: bool = False
    JOBS_POST_TO_NOTION: bool = True
    JOBS_MAX_PAGES: Optional[int] = 1
    JOBS_PER_KEYWORD_LIMIT: Optional[int] = 5
    JOBS_RETRY_ATTEMPTS: int = 3
    JOBS_RETRY_DELAY_SECONDS: int = 300
    JOBS_FAILURE_STOP_AFTER_DAYS: int = 3

    # --- Phase 6: heartbeat / proactive loop ----------------------------
    # Default OFF: pilot in one channel before any wider rollout. The kill
    # switch is read at the top of every tick so it can be flipped without
    # a redeploy.
    ROO_HEARTBEAT_ENABLED: bool = False
    # Directory of per-channel HEARTBEAT.md files, keyed by Slack channel
    # ID (e.g. data/heartbeats/C0123ABC.md). Operators add a file per
    # channel that opts in.
    HEARTBEAT_DIR: str = "data/heartbeats"
    # Light context = how many recent messages to feed the T1 classify
    # pass. Keep this small — the whole point of T1 is a cheap "should I
    # act?" decision; if you need 50 messages of context to decide that,
    # the heartbeat has the wrong job description.
    HEARTBEAT_LIGHT_CONTEXT_MESSAGES: int = 10
    # Full context = how many messages the T3 act path sees. Larger than
    # light because by the time we're acting, the cost is justified.
    HEARTBEAT_FULL_CONTEXT_MESSAGES: int = 40

    @property
    def default_llm_provider(self) -> str:
        """Determine default LLM provider based on available keys."""
        if self.GOOGLE_API_KEY:
            return "gemini"
        if self.OPENAI_API_KEY:
            return "openai"
        if self.ANTHROPIC_API_KEY:
            return "anthropic"
        raise ValueError("No LLM API key configured")


# Singleton settings instance
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Get or create the settings singleton."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
