# Деректер қорының сызбасы

```mermaid
erDiagram
    USER ||--|| PROFILE : "OneToOne"
    USER ||--o{ BOOKING : "ForeignKey"
    CATEGORY ||--o{ PARKING_SPOT : "ForeignKey"
    PARKING_SPOT ||--o{ BOOKING : "ForeignKey"
    USER {
        int id PK
        string username
        string first_name
        string password
    }
    PROFILE {
        int id PK
        int user_id FK
        string role "driver | admin"
        string phone
        string car_number
        string organization
        string position
        string principal
        string document_number
        string verification "pending | approved | rejected"
        string reject_reason
        datetime verified_at
    }
    CATEGORY {
        int id PK
        string name UK
        int hourly_price
    }
    PARKING_SPOT {
        int id PK
        string number UK
        int category_id FK
        string status "working | maintenance | closed"
        string description
    }
    BOOKING {
        int id PK
        int user_id FK
        int spot_id FK
        datetime start
        datetime end
        text passengers
        string purpose
        string status "active | cancelled"
        datetime created_at
        datetime cancelled_at
    }
```

## Байланыстар
| Байланыс | Түрі | on_delete |
|---|---|---|
| Profile.user → User | OneToOne | CASCADE |
| ParkingSpot.category → Category | ForeignKey | PROTECT |
| Booking.user → User | ForeignKey | PROTECT |
| Booking.spot → ParkingSpot | ForeignKey | PROTECT |

Брон тарихы бар орын не пайдаланушы жойылмайды (PROTECT). Брондар жойылмайды, `status=cancelled` болып архивтеледі.

## Миграциялар
- `0001_initial`: Category, ParkingSpot, Booking, Profile.
- `0002_verification_and_passengers`: жүргізушіні тексеру өрістері, жолаушылар мен мақсат; бұрынғы профильдер «расталған» болады.

## Бизнес-ереже (Booking.clean)
1. Аяқталу уақыты басталудан кейін.
2. Жүргізушінің тіркеуі расталған (`Profile.verification = approved`).
3. Өткен уақытқа жаңа брон жоқ.
4. Орын жұмыс істеп тұр (`ParkingSpot.status = working`).
5. Орын таңдалған аралықта бос: белсенді брондармен қиылыспайды.
