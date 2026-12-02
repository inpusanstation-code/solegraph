# ERD: 원천 데이터 (PostgreSQL)

원천 DB는 공장의 ERP·MES·QMS를 흉내 낸 **정규화된 관계형 스키마**다. 온톨로지는 이 테이블들을 읽어 만든다 ([온톨로지 설계서](ontology-design.md)). DDL은 Day 3에 `backend/sql/schema.sql`로 작성한다.

```mermaid
erDiagram
    brands ||--o{ shoe_models : owns
    brands ||--o{ customer_orders : places
    shoe_models ||--o{ customer_orders : "ordered as"
    shoe_models ||--o{ bom_items : "has BOM"
    materials ||--o{ bom_items : "used in"
    suppliers ||--o{ purchase_orders : receives
    materials ||--o{ purchase_orders : "ordered as"
    purchase_orders ||--o{ material_lots : "delivered as"
    suppliers ||--o{ material_lots : delivers
    materials ||--o{ material_lots : "lot of"
    customer_orders ||--o{ production_orders : "fulfilled by"
    production_lines ||--o{ production_orders : runs
    production_lines ||--o{ machines : contains
    production_orders ||--o{ lot_consumption : consumes
    material_lots ||--o{ lot_consumption : "consumed in"
    production_orders ||--o{ inspections : "inspected by"
    inspections ||--o{ defects : finds
    machines |o--o{ defects : "suspected in"

    brands {
        text brand_id PK
        text name
        text country
    }
    suppliers {
        text supplier_id PK
        text name
        text country
        text material_category
        int lead_time_days
        numeric rating
    }
    materials {
        text material_id PK
        text name
        text category
        text unit
    }
    shoe_models {
        text model_id PK
        text brand_id FK
        text name
        text category
        text season
    }
    bom_items {
        text model_id PK,FK
        text material_id PK,FK
        text component PK
        numeric qty_per_pair
    }
    customer_orders {
        text order_id PK
        text brand_id FK
        text model_id FK
        int qty_pairs
        date due_date
        text status
    }
    purchase_orders {
        text po_id PK
        text supplier_id FK
        text material_id FK
        numeric qty
        date ordered_at
        date promised_date
        date received_date
        text status
    }
    material_lots {
        text lot_id PK
        text material_id FK
        text supplier_id FK
        text po_id FK
        date received_at
        numeric qty
        text status
    }
    production_lines {
        text line_id PK
        text name
        text process
    }
    machines {
        text machine_id PK
        text line_id FK
        text machine_type
        date installed_at
    }
    production_orders {
        text prod_order_id PK
        text order_id FK
        text line_id FK
        date planned_start
        date planned_end
        int qty_planned
        int qty_good
        text status
    }
    lot_consumption {
        text prod_order_id PK,FK
        text lot_id PK,FK
        numeric qty_used
    }
    inspections {
        text inspection_id PK
        text prod_order_id FK
        date inspected_at
        int sample_size
        int defect_count
        text result
    }
    defects {
        text defect_id PK
        text inspection_id FK
        text machine_id FK
        text defect_type
        text severity
    }
    action_log {
        bigint action_id PK
        text action_type
        jsonb parameters
        text status
        text proposed_by
        text decided_by
        timestamptz created_at
        timestamptz decided_at
    }
```

## 설계 메모

- **15개 테이블, 3정규형.** 반복 그룹(BOM, 로트 투입)은 `bom_items`, `lot_consumption` 연결 테이블로 분리했다.
- **`material_lots.supplier_id`는 `purchase_orders`에서 유도할 수 있지만 남겨 둔다.** 실제 공장에서는 발주 없이 들어오는 샘플·긴급 입고가 있어서다. 대신 값이 어긋나지 않도록 생성기와 검증 테스트에서 일치를 확인한다.
- **`defects.machine_id`는 NULL 허용.** 원인 설비가 특정되지 않는 불량이 많다.
- **`action_log`는 온톨로지에 넣지 않는다.** 업무 객체가 아니라 감사 기록이다. 액션의 제안·승인·거절·실행 상태와 누가 결정했는지를 남긴다.
- 상태 값(`status`, `category` 등)은 `CHECK` 제약으로 막고, 허용 값은 온톨로지 YAML의 `enum`과 같게 유지한다.
