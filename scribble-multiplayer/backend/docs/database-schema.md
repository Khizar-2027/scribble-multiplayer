
# Scribble — Database Schema

## 1. Overview

Scribble uses PostgreSQL as its relational database.

The backend uses:
- SQLAlchemy 2.0 for ORM models.
- Async SQLAlchemy for database operations.
- Alembic for database migrations.
- UUID primary keys for entities.
- Timezone-aware timestamps for date and time fields.

The database is designed to preserve game history and maintain relationships between rooms, memberships, games, players, turns, guesses, and score events.

## 2. Database Tables

The database contains seven application tables.

| Table | Responsibility |
|---|---|
| rooms | Stores game room information and room settings. |
| room_memberships | Tracks users who join a room. |
| games | Stores individual games played inside a room. |
| game_players | Tracks room members participating in a particular game. |
| turns | Stores drawing turns, including the secret word and timing. |
| guesses | Stores guesses submitted by players. |
| score_events | Stores score changes as an append-only ledger. |

Alembic also maintains an `alembic_version` table to track the current migration revision.

## 3. Table Relationships

### Room

- A room can have multiple room memberships.
- A room can have multiple games.
- A room can reference one host membership.
- A host membership is optional during initial room creation.

### RoomMembership

- A membership belongs to one room.
- A membership can participate in multiple games through GamePlayer records.
- A membership has a connection status: connected, disconnected, or left.

### Game

- A game belongs to one room.
- A game can have multiple game players.
- A game can contain multiple turns.
- A game can contain multiple score events.

### GamePlayer

- A game player belongs to one game.
- A game player references one room membership.
- A game player can submit multiple guesses.
- A game player can draw multiple turns.
- A game player can receive multiple score events.

### Turn

- A turn belongs to one game.
- A turn has one drawing player.
- A turn can have multiple guesses.
- A turn can have multiple score events.
- The secret word must remain server-side and must not be broadcast to all room participants.

### Guess

- A guess belongs to one turn.
- A guess belongs to one game player.
- Multiple guesses from the same player during a turn are allowed.

### ScoreEvent

- A score event belongs to one game.
- A score event belongs to one game player.
- A score event may reference a turn.
- Score events are treated as an append-only record of score changes.

## 4. Relationship Diagram

```mermaid
erDiagram
    ROOMS ||--o{ ROOM_MEMBERSHIPS : contains
    ROOM_MEMBERSHIPS o|--o| ROOMS : hosts
    ROOMS ||--o{ GAMES : contains

    GAMES ||--o{ GAME_PLAYERS : has
    ROOM_MEMBERSHIPS ||--o{ GAME_PLAYERS : participates

    GAMES ||--o{ TURNS : contains
    GAME_PLAYERS ||--o{ TURNS : draws

    TURNS ||--o{ GUESSES : receives
    GAME_PLAYERS ||--o{ GUESSES : submits

    GAMES ||--o{ SCORE_EVENTS : records
    GAME_PLAYERS ||--o{ SCORE_EVENTS : receives
    TURNS o|--o{ SCORE_EVENTS : references
```

## 5. Important Constraints

### Rooms

- Room code must be unique.
- A host membership can be assigned to at most one room.
- Maximum players must be between 2 and 8.
- Valid statuses: waiting, in_game, closed.

### Room Memberships

- Every membership must reference an existing room.
- Valid statuses: connected, disconnected, left.

### Games

- Every game must reference an existing room.
- Total turns cannot be negative.
- Turn duration must be greater than zero.
- Valid statuses: waiting, in_progress, completed.

### Game Players

- A membership can participate only once in a particular game.
- Join order must be greater than zero.
- Valid statuses: active, left, disconnected.

### Turns

- Turn numbers must be positive.
- Turn numbers must be unique within a game.
- End time must be later than start time.
- Valid statuses: pending, in_progress, completed, skipped.

### Guesses

- Every guess must reference an existing turn and game player.
- Points awarded cannot be negative.

### Score Events

- Every score event must reference an existing game and game player.
- Turn reference is optional.
- Points delta can be positive or negative.

## 6. Foreign Keys and Deletion Strategy

The database uses foreign keys to protect relationships.

Most foreign keys use ON DELETE RESTRICT to prevent deleting records that are still referenced by historical game data.

The room host relationship uses ON DELETE SET NULL.

The room and room_memberships tables have a circular foreign-key relationship:

- room_memberships.room_id references rooms.id.
- rooms.host_membership_id references room_memberships.id.

The host membership reference is nullable to support initial room creation.

Room creation should eventually happen in one database transaction:

1. Create the room.
2. Create the host membership.
3. Update the room with the host membership ID.
4. Commit the transaction.

This prevents partially created room records.

## 7. Application-Level Integrity Rules

Some consistency rules cannot be guaranteed by the current individual foreign keys alone.

The application/service layer must validate:

1. A GamePlayer's room membership belongs to the same room as its game.
2. A Turn's drawing player belongs to the same game as the turn.
3. A Guess's player belongs to the game containing the guess's turn.
4. A ScoreEvent's player and turn belong to the same game.
5. A room's host membership belongs to that same room.

These validations should be performed within appropriate database transactions.

## 8. Score Architecture

ScoreEvent is the source of truth for score changes.

Instead of relying only on a mutable total score field, the application records score changes as individual events.

The current score can be calculated by summing the points_delta values for a game player.

This provides a history of how scores were earned or changed.

## 9. Migration Management

Alembic manages database schema changes.

Current migrations:

| Revision | Description |
|---|---|
| 64ad38d03e55 | Create initial schema |
| 565c78630daa | Add missing game room foreign key |

Current migration revision: `565c78630daa`

Migration commands:

```bash
# Create a migration
alembic revision --autogenerate -m "description"

# Apply all migrations
alembic upgrade head

# Check current revision
alembic current

# Check model/database differences
alembic check

# Downgrade one revision
alembic downgrade -1
```

## 10. Future Considerations

The following decisions and improvements remain for future implementation:

- Define reconnect behavior for room memberships.
- Decide whether session token hashes need a composite unique constraint.
- Implement atomic room and host membership creation.
- Add application-level cross-table consistency validation.
- Implement room expiration and cleanup policies.
- Protect secret words from room-wide WebSocket broadcasts.
- Add automated database integrity tests.
