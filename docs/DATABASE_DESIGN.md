# PulzTube Database Design (WBS 7.1.1 – 7.1.3)

## 1. Entity-Relationship Diagram (3NF Normalized Schema)

```mermaid
erDiagram
    CUSTOM_USER ||--o{ CHANNEL_STAT : "records"
    CUSTOM_USER ||--o{ CONTENT_ITEM : "owns"
    CUSTOM_USER ||--o{ CONTENT_STATUS_LOG : "logs"
    CUSTOM_USER ||--o{ AI_EVALUATION : "generates"
    CUSTOM_USER ||--o{ CREATOR_GOAL : "sets"
    CUSTOM_USER ||--o{ REMINDER : "schedules"
    CONTENT_ITEM ||--o{ CONTENT_STATUS_LOG : "tracks"
    CONTENT_ITEM ||--o{ REMINDER : "triggers"

    CUSTOM_USER {
        bigint id PK
        varchar username UK
        varchar email UK
        varchar password
        varchar first_name
        varchar last_name
        varchar role
        varchar channel_name
        varchar channel_id
        varchar niche
        text content_interests
        varchar contact_number
        varchar profile_photo
        datetime date_joined
    }

    CHANNEL_STAT {
        bigint id PK
        bigint user_id FK
        int subscriber_count
        int video_count
        bigint view_count
        datetime recorded_at
    }

    CONTENT_ITEM {
        bigint id PK
        bigint user_id FK
        varchar title
        text description
        varchar niche
        varchar status
        date target_date
        datetime created_at
        datetime updated_at
    }

    CONTENT_STATUS_LOG {
        bigint id PK
        bigint content_item_id FK
        bigint changed_by_id FK
        varchar from_status
        varchar to_status
        varchar note
        datetime changed_at
    }

    AI_EVALUATION {
        bigint id PK
        bigint user_id FK
        varchar evaluation_type
        varchar title
        jsonb input_payload
        jsonb result_payload
        smallint score
        boolean used_fallback
        varchar thumbnail_image
        datetime created_at
    }

    CREATOR_GOAL {
        bigint id PK
        bigint user_id FK
        varchar title
        varchar category
        int target_value
        int current_value
        varchar unit
        date deadline
        varchar status
        text notes
        datetime created_at
        datetime updated_at
    }

    REMINDER {
        bigint id PK
        bigint user_id FK
        bigint content_item_id FK
        varchar title
        varchar reminder_type
        date due_date
        text notes
        boolean is_dismissed
        datetime created_at
    }
```

---

## 2. Data Dictionary (WBS 7.1.2)

### `accounts_customuser`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | PK | Unique user identifier |
| `username` | `VARCHAR(150)` | UNIQUE, NOT NULL | Login handle |
| `email` | `VARCHAR(254)` | UNIQUE, NOT NULL | Case-insensitive unique creator email |
| `role` | `VARCHAR(10)` | Choices: `CREATOR`, `ADMIN` | Access control role |
| `channel_name` | `VARCHAR(150)` | Blank allowed | Creator's YouTube channel name |
| `channel_id` | `VARCHAR(100)` | Blank allowed | YouTube `@handle` or `UC...` Channel ID |
| `niche` | `VARCHAR(100)` | Blank allowed | Primary content niche |
| `content_interests` | `TEXT` | Blank allowed | Creator strategy notes & topic focus |
| `contact_number` | `VARCHAR(20)` | Blank allowed, regex validated | Optional phone number |
| `profile_photo` | `VARCHAR(100)` | Nullable, max 5 MB | Uploaded avatar path |

### `dashboard_channelstat`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | PK | Snapshot ID |
| `user_id` | `ForeignKey` | FK → `CustomUser` (`CASCADE`) | Owning creator |
| `subscriber_count` | `PositiveIntegerField` | `>= 0` | Public subscriber count |
| `video_count` | `PositiveIntegerField` | `>= 0` | Public video count |
| `view_count` | `PositiveBigIntegerField` | `>= 0` | Lifetime public views |
| `recorded_at` | `DateTimeField` | `auto_now_add=True` | Timestamp of retrieval/entry |

### `dashboard_contentitem`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | PK | Planned video ID |
| `user_id` | `ForeignKey` | FK → `CustomUser` (`CASCADE`), Indexed | Owning creator |
| `title` | `VARCHAR(255)` | `MinLengthValidator(3)`, NOT NULL | Planned video title |
| `description` | `TEXT` | Blank allowed | Video outline/notes |
| `niche` | `VARCHAR(100)` | Blank allowed | Topic niche |
| `status` | `VARCHAR(15)` | 7 choices (`IDEA`..`PUBLISHED`), Indexed | Production stage |
| `target_date` | `DateField` | Nullable, business-rule validated, Indexed | Planned upload date |
| `created_at` / `updated_at` | `DateTimeField` | Auto timestamps | Audit timestamps |

### `dashboard_contentstatuslog`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | PK | Transition log ID |
| `content_item_id` | `ForeignKey` | FK → `ContentItem` (`CASCADE`) | Tracked video |
| `changed_by_id` | `ForeignKey` | FK → `CustomUser` (`CASCADE`) | User who updated stage |
| `from_status` / `to_status` | `VARCHAR(15)` | 7 choices | Previous and new stage |
| `note` | `VARCHAR(255)` | Blank allowed | Transition context |
| `changed_at` | `DateTimeField` | `auto_now_add=True` | Transition timestamp |

### `dashboard_aievaluation`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | PK | Saved AI result ID |
| `user_id` | `ForeignKey` | FK → `CustomUser` (`CASCADE`), Indexed | Owning creator |
| `evaluation_type` | `VARCHAR(20)` | 7 choices (`NICHE`..`GROWTH`), Indexed | AI tool category |
| `title` | `VARCHAR(255)` | `MinLengthValidator(2)` | Input summary title |
| `input_payload` | `JSONField` | Default `{}` | Submitted prompt inputs |
| `result_payload` | `JSONField` | Default `{}` | Structured AI/fallback result |
| `score` | `PositiveSmallIntegerField` | Nullable, `>= 0` | Evaluation score (0–100) |
| `used_fallback` | `BooleanField` | Default `False` | True when rule-based fallback ran |
| `thumbnail_image` | `ImageField` | Nullable, max 5 MB | Optional uploaded draft thumbnail |
| `created_at` | `DateTimeField` | `auto_now_add=True`, Indexed | Creation timestamp |

### `dashboard_creatorgoal`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | PK | Goal ID |
| `user_id` | `ForeignKey` | FK → `CustomUser` (`CASCADE`), Indexed | Owning creator |
| `title` | `VARCHAR(200)` | `MinLengthValidator(3)` | Goal description |
| `category` | `VARCHAR(20)` | 5 choices (`UPLOADS`..`CUSTOM`) | Goal category |
| `target_value` / `current_value` | `PositiveIntegerField` | Target `>= 1`, Current `>= 0` | Numeric target & progress |
| `unit` | `VARCHAR(50)` | Default `"videos"` | Unit of measure |
| `deadline` | `DateField` | Nullable | Optional goal target date |
| `status` | `VARCHAR(15)` | `ACTIVE`, `COMPLETED`, `PAUSED`, Indexed | Auto-completes at 100% |
| `notes` | `TEXT` | Blank allowed | Supporting goal notes |

### `dashboard_reminder`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `BigAutoField` | PK | Reminder ID |
| `user_id` | `ForeignKey` | FK → `CustomUser` (`CASCADE`), Indexed | Owning creator |
| `content_item_id` | `ForeignKey` | FK → `ContentItem` (`CASCADE`), Nullable | Optional linked video |
| `title` | `VARCHAR(200)` | `MinLengthValidator(3)` | Reminder title |
| `reminder_type` | `VARCHAR(25)` | 4 choices | Alert category |
| `due_date` | `DateField` | NOT NULL, Indexed | Scheduled due date |
| `notes` | `TEXT` | Blank allowed | Extra details |
| `is_dismissed` | `BooleanField` | Default `False`, Indexed | Done/dismissed flag |

---

## 3. Data Security & Regular Backups (WBS 7.1.4 – 7.1.5)
- **Per-Creator Record Access:** All creator views scope queries strictly to `user=request.user` (`CreatorOwnedContentMixin`, `CreatorOwnedEvaluationMixin`, `CreatorOwnedGoalMixin`, `CreatorOwnedReminderMixin`).
- **Regular Data Backups:** Run `python manage.py backup_data` to export a timestamped JSON snapshot of all `accounts` and `dashboard` tables into `backups/`.
