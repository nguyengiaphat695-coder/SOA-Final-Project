-- Baseline schema of payment_db at commit dc88e72, exactly as created by the baseline service code
-- (SQLAlchemy Base.metadata.create_all). Source: pg_dump --schema-only --no-owner --no-privileges, P6-00.
-- Do not edit: later schema changes go into new revisions.

CREATE TABLE public.payment_logs (
    id uuid NOT NULL,
    payment_id uuid NOT NULL,
    event_type character varying(40) NOT NULL,
    raw_payload jsonb,
    is_valid_signature boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_payment_logs_event_type CHECK (((event_type)::text = ANY ((ARRAY['CREATE_URL'::character varying, 'RETURN_CALLBACK'::character varying, 'IPN_CALLBACK'::character varying, 'COD_CONFIRM'::character varying, 'CANCEL'::character varying, 'SIGNATURE_INVALID'::character varying])::text[])))
);

CREATE TABLE public.payments (
    id uuid NOT NULL,
    txn_ref character varying(64) NOT NULL,
    order_id uuid NOT NULL,
    order_code character varying(32) NOT NULL,
    user_id uuid NOT NULL,
    method character varying(20) NOT NULL,
    amount integer NOT NULL,
    status character varying(20) NOT NULL,
    idempotency_key character varying(128),
    vnp_transaction_no character varying(64),
    vnp_bank_code character varying(30),
    vnp_response_code character varying(10),
    payment_url text,
    paid_at timestamp with time zone,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_payments_amount CHECK ((amount > 0)),
    CONSTRAINT ck_payments_method CHECK (((method)::text = ANY ((ARRAY['VNPAY'::character varying, 'COD'::character varying])::text[]))),
    CONSTRAINT ck_payments_status CHECK (((status)::text = ANY ((ARRAY['PENDING'::character varying, 'COD_PENDING'::character varying, 'PAID'::character varying, 'FAILED'::character varying, 'CANCELLED'::character varying])::text[])))
);

ALTER TABLE ONLY public.payment_logs
    ADD CONSTRAINT payment_logs_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT payments_idempotency_key_key UNIQUE (idempotency_key);

ALTER TABLE ONLY public.payments
    ADD CONSTRAINT payments_pkey PRIMARY KEY (id);

CREATE INDEX ix_payment_logs_payment_id ON public.payment_logs USING btree (payment_id);

CREATE INDEX ix_payments_order_code ON public.payments USING btree (order_code);

CREATE INDEX ix_payments_order_id ON public.payments USING btree (order_id);

CREATE UNIQUE INDEX ix_payments_txn_ref ON public.payments USING btree (txn_ref);

CREATE INDEX ix_payments_user_id ON public.payments USING btree (user_id);

ALTER TABLE ONLY public.payment_logs
    ADD CONSTRAINT payment_logs_payment_id_fkey FOREIGN KEY (payment_id) REFERENCES public.payments(id) ON DELETE CASCADE;
