-- Baseline schema of shipping_db at commit dc88e72, exactly as created by the baseline service code
-- (SQLAlchemy Base.metadata.create_all). Source: pg_dump --schema-only --no-owner --no-privileges, P6-00.
-- Do not edit: later schema changes go into new revisions.

CREATE TABLE public.shipments (
    id uuid NOT NULL,
    tracking_code character varying(40) NOT NULL,
    order_id uuid NOT NULL,
    order_code character varying(32) NOT NULL,
    user_id uuid NOT NULL,
    carrier_name character varying(80) NOT NULL,
    recipient_name character varying(120) NOT NULL,
    recipient_phone character varying(20) NOT NULL,
    province character varying(100) NOT NULL,
    full_address character varying(500) NOT NULL,
    zone character varying(30) NOT NULL,
    shipping_fee integer NOT NULL,
    status character varying(30) NOT NULL,
    estimated_delivery_date date,
    delivered_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_shipments_status CHECK (((status)::text = ANY ((ARRAY['READY_TO_SHIP'::character varying, 'PICKED_UP'::character varying, 'IN_TRANSIT'::character varying, 'OUT_FOR_DELIVERY'::character varying, 'DELIVERED'::character varying, 'RETURNED'::character varying, 'CANCELLED'::character varying])::text[])))
);

CREATE TABLE public.tracking_events (
    id uuid NOT NULL,
    shipment_id uuid NOT NULL,
    status character varying(30) NOT NULL,
    location character varying(150),
    description character varying(255) NOT NULL,
    created_by character varying(30) NOT NULL,
    created_at timestamp with time zone NOT NULL
);

ALTER TABLE ONLY public.shipments
    ADD CONSTRAINT shipments_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.tracking_events
    ADD CONSTRAINT tracking_events_pkey PRIMARY KEY (id);

CREATE INDEX ix_shipments_order_code ON public.shipments USING btree (order_code);

CREATE UNIQUE INDEX ix_shipments_order_id ON public.shipments USING btree (order_id);

CREATE UNIQUE INDEX ix_shipments_tracking_code ON public.shipments USING btree (tracking_code);

CREATE INDEX ix_shipments_user_id ON public.shipments USING btree (user_id);

CREATE INDEX ix_tracking_events_shipment_id ON public.tracking_events USING btree (shipment_id);

ALTER TABLE ONLY public.tracking_events
    ADD CONSTRAINT tracking_events_shipment_id_fkey FOREIGN KEY (shipment_id) REFERENCES public.shipments(id) ON DELETE CASCADE;
