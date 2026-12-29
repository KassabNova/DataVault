"""E3 task 2 + E9 task 1: events calendar and rebuilt tournaments.

New: event_space, event_series, event, event_signup, external_event,
private_event_request; tournament (with event_id), tournament_player,
tournament_round, tournament_match, prize_rule, tournament_prize;
sale_line.tournament_player_id. The old tournament tables are empty (cleared
at the E1 switch-over) and are dropped. Seeds the bookable spaces and two
example weekly series (D12).

Revision ID: a7c4e5f6b100
Revises: f6b3d4e5a900
"""
import sqlalchemy as sa
from alembic import op

revision = "a7c4e5f6b100"
down_revision = "f6b3d4e5a900"
branch_labels = None
depends_on = None

TS = (sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
      sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()))


def _ts():
    return [sa.Column(c.name, c.type, server_default=c.server_default) for c in TS]


def upgrade() -> None:
    conn = op.get_bind()
    for t in ("tournament_round", "tournament_player", "tournament"):
        n = conn.execute(sa.text(f"SELECT COUNT(*) FROM {t}")).scalar()
        if n:
            raise RuntimeError(f"{t} has {n} rows; this migration expects the old tournament tables empty")
    op.drop_table("tournament_round")
    op.drop_table("tournament_player")
    op.drop_table("tournament")

    op.create_table(
        "event_space",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("name", sa.String(), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False), sa.Column("description", sa.String()),
        sa.Column("photo_url", sa.String()), sa.Column("private_bookable", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("parent_id", sa.Integer(), sa.ForeignKey("event_space.id")),  # parts of a bigger space
        sa.Column("sort", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    def template():
        return [
            sa.Column("kind", sa.String(), nullable=False, server_default="tournament"),  # tournament | casual | release | league | ludoteca | private | other
            sa.Column("game_id", sa.String(), sa.ForeignKey("game.id")),
            sa.Column("title", sa.String(), nullable=False),
            sa.Column("format", sa.String()),
            sa.Column("capacity", sa.Integer()),
            sa.Column("entry_fee_cents", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("space_id", sa.Integer(), sa.ForeignKey("event_space.id")),
            sa.Column("summary", sa.String()), sa.Column("description_md", sa.String()), sa.Column("prizes_text", sa.String()),
            sa.Column("cover_url", sa.String()),
            sa.Column("signup_mode", sa.String(), nullable=False, server_default="tournament"),  # none | list | tournament
            sa.Column("visibility", sa.String(), nullable=False, server_default="public"),  # public | unlisted | private
        ]
    op.create_table(
        "event_series",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("rule", sa.String(), nullable=False, server_default="weekly"),  # weekly | every_n_weeks | monthly_nth_weekday
        sa.Column("interval", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("weekday", sa.Integer(), nullable=False),  # 0 = Monday
        sa.Column("nth", sa.Integer()),
        sa.Column("start_time", sa.String(), nullable=False),  # "19:00" store-local
        sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="240"),
        sa.Column("starts_on", sa.Date()), sa.Column("ends_on", sa.Date()),
        sa.Column("generate_weeks", sa.Integer(), nullable=False, server_default="8"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        *template(),
        *_ts(),
    )
    op.create_table(
        "event",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("series_id", sa.Integer(), sa.ForeignKey("event_series.id")),
        sa.Column("starts_at", sa.DateTime(), nullable=False), sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="scheduled"),  # scheduled | cancelled | completed
        sa.Column("entry_sku_id", sa.Integer(), sa.ForeignKey("sku.id")),
        sa.Column("edited_by_hand", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source", sa.String(), nullable=False, server_default="local"),  # local | wizards | pokemon
        sa.Column("external_id", sa.String()), sa.Column("external_locked_fields", sa.String()),
        sa.Column("created_by", sa.Integer()),
        *template(),
        *_ts(),
    )
    op.create_index("ix_event_starts", "event", ["starts_at"])
    op.create_index("ux_event_series_start", "event", ["series_id", "starts_at"], unique=True,
                    sqlite_where=sa.text("series_id IS NOT NULL"))
    op.create_index("ux_event_external", "event", ["source", "external_id"], unique=True,
                    sqlite_where=sa.text("external_id IS NOT NULL"))
    op.create_table(
        "event_signup",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("event.id"), nullable=False),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id")), sa.Column("guest_name", sa.String()),
        sa.Column("status", sa.String(), nullable=False, server_default="signed_up"),  # signed_up | waitlist | cancelled | attended
        *_ts(),
    )
    op.create_index("ux_event_signup_customer", "event_signup", ["event_id", "customer_id"], unique=True,
                    sqlite_where=sa.text("customer_id IS NOT NULL"))
    op.create_table(
        "external_event",
        sa.Column("id", sa.Integer(), primary_key=True), sa.Column("source", sa.String(), nullable=False),
        sa.Column("external_id", sa.String(), nullable=False), sa.Column("payload", sa.String(), nullable=False),
        sa.Column("hash", sa.String(), nullable=False), sa.Column("first_seen_at", sa.DateTime()),
        sa.Column("last_seen_at", sa.DateTime()), sa.Column("gone_at", sa.DateTime()), sa.Column("missing_runs", sa.Integer(), server_default="0"),
        sa.UniqueConstraint("source", "external_id", name="uq_external_event"),
    )
    op.create_table(
        "private_event_request",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id")),
        sa.Column("contact_name", sa.String(), nullable=False), sa.Column("contact_email", sa.String(), nullable=False),
        sa.Column("contact_phone", sa.String()), sa.Column("date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.String(), nullable=False), sa.Column("hours", sa.Integer(), nullable=False),
        sa.Column("people", sa.Integer(), nullable=False), sa.Column("space_id", sa.Integer(), sa.ForeignKey("event_space.id")),
        sa.Column("occasion", sa.String()), sa.Column("notes", sa.String()),
        sa.Column("status", sa.String(), nullable=False, server_default="new"),  # new | proposed | accepted | declined | cancelled
        sa.Column("staff_reply", sa.String()), sa.Column("event_id", sa.Integer(), sa.ForeignKey("event.id")),
        *_ts(),
    )

    op.create_table(
        "tournament",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("event.id"), nullable=False, unique=True),
        sa.Column("name", sa.String(), nullable=False), sa.Column("game_id", sa.String(), sa.ForeignKey("game.id"), nullable=False),
        sa.Column("format", sa.String()),
        sa.Column("kind", sa.String(), nullable=False, server_default="swiss"),  # swiss | swiss_top_cut | single_elimination | casual
        sa.Column("status", sa.String(), nullable=False, server_default="registration"),
        sa.Column("max_players", sa.Integer()), sa.Column("entry_fee_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("swiss_rounds", sa.Integer()), sa.Column("top_cut_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("round_minutes", sa.Integer(), nullable=False, server_default="50"),
        sa.Column("late_reg_until_round", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("tiebreak_profile", sa.String(), nullable=False, server_default="mtr"),
        sa.Column("pairing_seed", sa.Integer()), sa.Column("public_code", sa.String(), unique=True),
        sa.Column("rules_notes", sa.String()), sa.Column("completed_at", sa.DateTime()), sa.Column("prizes_paid_at", sa.DateTime()),
        *_ts(),
    )
    op.create_table(
        "tournament_player",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tournament_id", sa.Integer(), sa.ForeignKey("tournament.id"), nullable=False),
        sa.Column("customer_id", sa.Integer(), sa.ForeignKey("customer.id")),
        sa.Column("display_name", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="checked_in"),
        sa.Column("signed_up_at", sa.DateTime(), server_default=sa.func.now()), sa.Column("checked_in_at", sa.DateTime()),
        sa.Column("dropped_after_round", sa.Integer()),
        sa.Column("payment_status", sa.String(), nullable=False, server_default="unpaid"),  # unpaid | paid | waived
        sa.Column("sale_line_id", sa.Integer()), sa.Column("waive_reason", sa.String()),
        sa.Column("final_place", sa.Integer()), sa.Column("attendance_awarded_at", sa.DateTime()),
    )
    op.create_index("ux_tournament_player_customer", "tournament_player", ["tournament_id", "customer_id"], unique=True,
                    sqlite_where=sa.text("customer_id IS NOT NULL"))
    op.create_table(
        "tournament_round",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tournament_id", sa.Integer(), sa.ForeignKey("tournament.id"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("stage", sa.String(), nullable=False, server_default="swiss"),
        sa.Column("status", sa.String(), nullable=False, server_default="paired"),  # paired | in_progress | finished
        sa.Column("started_at", sa.DateTime()), sa.Column("timer_ends_at", sa.DateTime()),
        sa.Column("paused_remaining_seconds", sa.Integer()),
        sa.UniqueConstraint("tournament_id", "number", name="uq_tournament_round"),
    )
    op.create_table(
        "tournament_match",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("round_id", sa.Integer(), sa.ForeignKey("tournament_round.id"), nullable=False),
        sa.Column("table_number", sa.Integer(), nullable=False),
        sa.Column("player1_id", sa.Integer(), sa.ForeignKey("tournament_player.id"), nullable=False),
        sa.Column("player2_id", sa.Integer(), sa.ForeignKey("tournament_player.id")),
        sa.Column("p1_games", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("p2_games", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("draws", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("result", sa.String(), nullable=False, server_default="pending"),  # pending | p1 | p2 | draw | double_loss | bye
        sa.Column("reported_at", sa.DateTime()), sa.Column("reported_by", sa.Integer()),
    )
    op.create_index("ix_tournament_match_round", "tournament_match", ["round_id"])
    op.create_table(
        "prize_rule",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tournament_id", sa.Integer(), sa.ForeignKey("tournament.id"), nullable=False),
        sa.Column("place_from", sa.Integer(), nullable=False), sa.Column("place_to", sa.Integer(), nullable=False),
        sa.Column("basis", sa.String(), nullable=False, server_default="fixed"),  # fixed | pct_of_fees
        sa.Column("credit_cents", sa.Integer(), nullable=False, server_default="0"), sa.Column("pct_bp", sa.Integer()),
        sa.Column("product_text", sa.String()),
    )
    op.create_table(
        "tournament_prize",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("tournament_id", sa.Integer(), sa.ForeignKey("tournament.id"), nullable=False),
        sa.Column("player_id", sa.Integer(), sa.ForeignKey("tournament_player.id"), nullable=False),
        sa.Column("place", sa.Integer(), nullable=False), sa.Column("credit_cents", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("product_text", sa.String()), sa.Column("ledger_entry_id", sa.Integer()), sa.Column("paid_at", sa.DateTime()),
    )
    with op.batch_alter_table("sale_line") as b:
        b.add_column(sa.Column("tournament_player_id", sa.Integer(), nullable=True))

    # Seeds (D12): play area split 8 + 16 seats; two example weekly series.
    conn.execute(sa.text(
        "INSERT INTO event_space (id, name, capacity, description, private_bookable, parent_id, sort) VALUES "
        "(1, 'Zona de juego completa', 24, 'Las dos mesas juntas.', 1, NULL, 1), "
        "(2, 'Zona de juego A', 8, 'Mesa para 8.', 1, 1, 2), "
        "(3, 'Zona de juego B', 16, 'Mesas para 16.', 1, 1, 3)"))
    games = {g for (g,) in conn.execute(sa.text("SELECT id FROM game")).all()}
    examples = [("riftbound", "Riftbound: torneo de los viernes", 4, "19:00", 10000, "Constructed", 3),
                ("mtg", "Magic Commander casual", 2, "18:00", 0, "Commander", 2)]
    for game, title, weekday, start, fee, fmt, space in examples:
        conn.execute(sa.text(
            "INSERT INTO event_series (rule, interval, weekday, start_time, duration_minutes, generate_weeks, active, kind, game_id, "
            "title, format, capacity, entry_fee_cents, space_id, summary, signup_mode, visibility) VALUES "
            "('weekly', 1, :w, :s, 240, 8, 1, :k, :g, :t, :f, :cap, :fee, :sp, :sum, :mode, 'public')"),
            {"w": weekday, "s": start, "k": "tournament" if fee else "casual", "g": game if game in games else None,
             "t": title + " (ejemplo)", "f": fmt, "cap": 16 if space == 3 else 8, "fee": fee, "sp": space,
             "sum": "Evento de ejemplo: edítalo o bórralo en el calendario.", "mode": "tournament" if fee else "list"})


def downgrade() -> None:
    with op.batch_alter_table("sale_line") as b:
        b.drop_column("tournament_player_id")
    for t in ("tournament_prize", "prize_rule", "tournament_match", "tournament_round", "tournament_player", "tournament",
              "private_event_request", "external_event", "event_signup", "event", "event_series", "event_space"):
        op.drop_table(t)
    op.create_table("tournament", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("name", sa.String(), nullable=False),
                    sa.Column("game_id", sa.String(), sa.ForeignKey("game.id"), nullable=False), sa.Column("format", sa.String()),
                    sa.Column("status", sa.String()), sa.Column("max_players", sa.Integer()),
                    sa.Column("entry_fee_cents", sa.Integer(), nullable=False, server_default="0"),
                    sa.Column("current_round", sa.Integer()), sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()))
    op.create_table("tournament_player", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("tournament_id", sa.Integer(), sa.ForeignKey("tournament.id"), nullable=False),
                    sa.Column("name", sa.String(), nullable=False), sa.Column("wins", sa.Integer()), sa.Column("losses", sa.Integer()),
                    sa.Column("draws", sa.Integer()), sa.Column("dropped", sa.Integer()))
    op.create_table("tournament_round", sa.Column("id", sa.Integer(), primary_key=True),
                    sa.Column("tournament_id", sa.Integer(), sa.ForeignKey("tournament.id"), nullable=False),
                    sa.Column("round_number", sa.Integer(), nullable=False), sa.Column("pairings", sa.String()))
