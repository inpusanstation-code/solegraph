# 온톨로지 설계서

- 정의 파일: [`ontology/shoe_factory.yaml`](../ontology/shoe_factory.yaml)
- 검증 코드: `backend/app/ontology/schema.py` (로드 시 교차 참조 검증)

## 1. 설계 원칙

1. **현업의 말로 이름 짓는다.** 테이블 `material_lots`가 아니라 `MaterialLot`(원자재 로트). 운영자와 LLM 모두 이 이름으로 질문한다.
2. **명사(Semantic)와 동사(Kinetic)를 나눈다.** 객체·속성·링크는 "무엇이 있나", 액션은 "무엇을 바꿀 수 있나". 액션 밖의 경로로는 데이터를 바꾸지 않는다.
3. **정의는 데이터다.** 타입·링크·액션을 YAML 한 파일에 선언하고, 파이프라인·API·에이전트가 이를 읽는다. 파일을 바꾸면 도메인이 바뀐다.
4. **추적 가능한 단위를 객체로 만든다.** 품질 추적은 "로트" 단위로 이뤄지므로 원자재와 로트를 분리했다.

## 2. 한눈에 보기

```mermaid
graph LR
    Brand -- PLACED --> CustomerOrder
    Brand -- OWNS_MODEL --> ShoeModel
    CustomerOrder -- FOR_MODEL --> ShoeModel
    ShoeModel -- "USES (component, qty)" --> Material
    PurchaseOrder -- ORDERED_FROM --> Supplier
    PurchaseOrder -- ORDERS --> Material
    Supplier -- DELIVERED --> MaterialLot
    MaterialLot -- OF_MATERIAL --> Material
    MaterialLot -- FROM_PO --> PurchaseOrder
    ProductionOrder -- FULFILLS --> CustomerOrder
    ProductionOrder -- "CONSUMED (qty)" --> MaterialLot
    ProductionOrder -- RUNS_ON --> ProductionLine
    Machine -- PART_OF --> ProductionLine
    Inspection -- INSPECTS --> ProductionOrder
    Defect -- FOUND_IN --> Inspection
    Defect -- CAUSED_BY --> Machine
```

## 3. Object Types (12)

| 타입 | 한글 | 원천 테이블 | 키 | 왜 객체인가 |
| --- | --- | --- | --- | --- |
| Brand | 브랜드 | brands | brand_id | 영향도 분석의 최종 답("어느 고객이 위험한가") |
| Supplier | 공급사 | suppliers | supplier_id | 납기·품질 문제의 출발점 |
| Material | 원자재 | materials | material_id | BOM과 발주의 기준 |
| ShoeModel | 신발 모델 | shoe_models | model_id | 주문과 BOM을 잇는 허브 |
| CustomerOrder | 고객주문 | customer_orders | order_id | 납기 위험의 단위 |
| PurchaseOrder | 구매발주 | purchase_orders | po_id | 약속 납기(promised_date)를 가진 지연의 단위 |
| MaterialLot | 원자재 로트 | material_lots | lot_id | 품질 추적과 격리의 단위 |
| ProductionLine | 생산라인 | production_lines | line_id | 공정(재단·재봉·저부·조립·마무리) 구분 |
| Machine | 설비 | machines | machine_id | 불량의 설비 원인 |
| ProductionOrder | 생산오더 | production_orders | prod_order_id | 로트 투입과 검사가 붙는 작업 단위 |
| Inspection | 품질검사 | inspections | inspection_id | 검사 결과(합격/불합격) |
| Defect | 불량 | defects | defect_id | 불량 유형·심각도, 원인 추적의 시작점 |

## 4. Link Types (16)

모든 링크는 `source.table`의 두 컬럼(`from_key`, `to_key`)으로 만들어진다. 외래키가 있는 테이블이든 연결 테이블이든 같은 방식이라 파이프라인이 단순해진다.

| 링크 | 방향 | 카디널리티 | 원천 | 속성 |
| --- | --- | --- | --- | --- |
| PLACED | Brand → CustomerOrder | 1:N | customer_orders | |
| FOR_MODEL | CustomerOrder → ShoeModel | N:1 | customer_orders | |
| OWNS_MODEL | Brand → ShoeModel | 1:N | shoe_models | |
| USES | ShoeModel → Material | N:M | bom_items | component, qty_per_pair |
| ORDERED_FROM | PurchaseOrder → Supplier | N:1 | purchase_orders | |
| ORDERS | PurchaseOrder → Material | N:1 | purchase_orders | |
| DELIVERED | Supplier → MaterialLot | 1:N | material_lots | |
| OF_MATERIAL | MaterialLot → Material | N:1 | material_lots | |
| FROM_PO | MaterialLot → PurchaseOrder | N:1 | material_lots | |
| FULFILLS | ProductionOrder → CustomerOrder | N:1 | production_orders | |
| RUNS_ON | ProductionOrder → ProductionLine | N:1 | production_orders | |
| CONSUMED | ProductionOrder → MaterialLot | N:M | lot_consumption | qty_used |
| PART_OF | Machine → ProductionLine | N:1 | machines | |
| INSPECTS | Inspection → ProductionOrder | N:1 | inspections | |
| FOUND_IN | Defect → Inspection | N:1 | defects | |
| CAUSED_BY | Defect → Machine | N:1 | defects | |

## 5. Action Types (4)

| 액션 | 대상 | 사전조건 | 효과 |
| --- | --- | --- | --- |
| QuarantineLot (로트 격리) | MaterialLot | status = available | status → quarantined |
| ReleaseLot (격리 해제) | MaterialLot | status = quarantined | status → available |
| HoldProductionOrder (생산 보류) | ProductionOrder | status ∈ {planned, in_progress} | status → on_hold |
| RescheduleProductionOrder (일정 변경) | ProductionOrder | status ∈ {planned, on_hold} | planned_start·planned_end ← 파라미터 |

액션 수명주기: `proposed → approved → applied` 또는 `proposed → rejected`. 모든 액션은 `reason`을 필수로 받고 `action_log`에 남는다. 에이전트는 `proposed`까지만 만들 수 있다.

## 6. Functions (계산 로직)

온톨로지 위에서 도는 읽기 전용 계산. Day 5~6에 구현한다.

| 함수 | 입력 | 출력 | 그래프 경로 |
| --- | --- | --- | --- |
| supplier_delay_impact | supplier_id, delay_days | 위험 고객주문(브랜드, 납기, 여유일) | Supplier ← PurchaseOrder → Material ← USES ← ShoeModel ← CustomerOrder ← Brand |
| defect_root_cause | defect_type, 기간 | 공통 로트·공급사·설비와 비율 | Defect → Inspection → ProductionOrder → MaterialLot → Supplier, Defect → Machine |

## 7. 설계 결정

| 결정 | 이유 |
| --- | --- |
| BOM을 객체가 아닌 **링크 속성**(USES의 component, qty)으로 | BOM 행은 그 자체로 조회·조치 대상이 아니다. 속성 그래프의 "관계에도 속성이 있다"는 장점을 보여준다 |
| Inspection과 Defect를 **분리** | 검사 1회에 불량 여러 건. 검사 합격률과 불량 유형 분석을 따로 할 수 있다 |
| 링크 방향은 **문장으로 읽히게** | "Supplier DELIVERED MaterialLot"처럼. 그래프 쿼리와 LLM 프롬프트 모두 읽기 쉬워진다 |
| 액션 효과를 **선언형**(property/set)으로 | 코드 없이 YAML만으로 새 액션 추가. 로드 시 대상 속성·enum 값까지 검증한다 |
| 공정 단계(재단~마무리)를 라인 **속성**으로 | MVP에서는 공정 간 흐름 추적까지 필요 없다. 확장 시 ProcessStep 객체로 승격 |
