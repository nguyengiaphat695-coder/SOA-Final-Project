-- Baseline schema of order_db at commit dc88e72, exactly as created by the baseline service code
-- (SQLAlchemy Base.metadata.create_all). Source: pg_dump --schema-only --no-owner --no-privileges, P6-00.
-- Do not edit: later schema changes go into new revisions.

CREATE TABLE public.cart_items (
    id uuid NOT NULL,
    cart_id uuid NOT NULL,
    book_id uuid NOT NULL,
    quantity integer NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_cart_items_quantity CHECK ((quantity > 0))
);

CREATE TABLE public.carts (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL
);

CREATE TABLE public.idempotency_keys (
    id uuid NOT NULL,
    user_id uuid NOT NULL,
    idempotency_key character varying(128) NOT NULL,
    request_hash character varying(64) NOT NULL,
    status character varying(20) NOT NULL,
    order_id uuid,
    response_status integer,
    response_body jsonb,
    created_at timestamp with time zone NOT NULL,
    expires_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_idempotency_status CHECK (((status)::text = ANY ((ARRAY['IN_PROGRESS'::character varying, 'COMPLETED'::character varying, 'FAILED'::character varying])::text[])))
);

CREATE TABLE public.order_items (
    id uuid NOT NULL,
    order_id uuid NOT NULL,
    book_id uuid NOT NULL,
    book_title_snapshot character varying(255) NOT NULL,
    book_isbn_snapshot character varying(20) NOT NULL,
    book_cover_snapshot character varying(500),
    unit_price integer NOT NULL,
    quantity integer NOT NULL,
    line_total integer NOT NULL,
    CONSTRAINT ck_order_items_quantity CHECK ((quantity > 0))
);

CREATE TABLE public.orders (
    id uuid NOT NULL,
    order_code character varying(32) NOT NULL,
    user_id uuid NOT NULL,
    status character varying(30) NOT NULL,
    payment_method character varying(20) NOT NULL,
    payment_status character varying(20) NOT NULL,
    subtotal integer NOT NULL,
    shipping_fee integer NOT NULL,
    total_amount integer NOT NULL,
    recipient_name character varying(120) NOT NULL,
    recipient_phone character varying(20) NOT NULL,
    province character varying(100) NOT NULL,
    district character varying(100) NOT NULL,
    ward character varying(100) NOT NULL,
    street_address character varying(255) NOT NULL,
    cancel_reason text,
    inventory_released boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_orders_payment_method CHECK (((payment_method)::text = ANY ((ARRAY['VNPAY'::character varying, 'COD'::character varying])::text[]))),
    CONSTRAINT ck_orders_payment_status CHECK (((payment_status)::text = ANY ((ARRAY['UNPAID'::character varying, 'PAID'::character varying, 'FAILED'::character varying, 'CANCELLED'::character varying])::text[]))),
    CONSTRAINT ck_orders_status CHECK (((status)::text = ANY ((ARRAY['PENDING_PAYMENT'::character varying, 'CONFIRMED'::character varying, 'PROCESSING'::character varying, 'SHIPPING'::character varying, 'DELIVERED'::character varying, 'CANCELLED'::character varying])::text[])))
);

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT cart_items_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.carts
    ADD CONSTRAINT carts_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.idempotency_keys
    ADD CONSTRAINT idempotency_keys_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.order_items
    ADD CONSTRAINT order_items_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.orders
    ADD CONSTRAINT orders_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT uq_cart_items_cart_book UNIQUE (cart_id, book_id);

ALTER TABLE ONLY public.idempotency_keys
    ADD CONSTRAINT uq_idempotency_user_key UNIQUE (user_id, idempotency_key);

CREATE INDEX ix_cart_items_cart_id ON public.cart_items USING btree (cart_id);

CREATE UNIQUE INDEX ix_carts_user_id ON public.carts USING btree (user_id);

CREATE INDEX ix_idempotency_keys_user_id ON public.idempotency_keys USING btree (user_id);

CREATE INDEX ix_order_items_order_id ON public.order_items USING btree (order_id);

CREATE UNIQUE INDEX ix_orders_order_code ON public.orders USING btree (order_code);

CREATE INDEX ix_orders_user_id ON public.orders USING btree (user_id);

ALTER TABLE ONLY public.cart_items
    ADD CONSTRAINT cart_items_cart_id_fkey FOREIGN KEY (cart_id) REFERENCES public.carts(id) ON DELETE CASCADE;

ALTER TABLE ONLY public.order_items
    ADD CONSTRAINT order_items_order_id_fkey FOREIGN KEY (order_id) REFERENCES public.orders(id) ON DELETE CASCADE;
