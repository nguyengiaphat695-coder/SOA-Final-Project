-- Baseline schema of catalog_db at commit dc88e72, exactly as created by the baseline service code
-- (SQLAlchemy Base.metadata.create_all). Source: pg_dump --schema-only --no-owner --no-privileges, P6-00.
-- Do not edit: later schema changes go into new revisions.

CREATE TABLE public.books (
    id uuid NOT NULL,
    isbn character varying(20) NOT NULL,
    title character varying(255) NOT NULL,
    slug character varying(280) NOT NULL,
    author character varying(150) NOT NULL,
    category_id uuid NOT NULL,
    publisher_id uuid NOT NULL,
    publish_year integer NOT NULL,
    pages integer NOT NULL,
    weight_grams integer NOT NULL,
    original_price integer NOT NULL,
    sale_price integer NOT NULL,
    stock_quantity integer NOT NULL,
    cover_url character varying(500) NOT NULL,
    description text,
    is_featured boolean NOT NULL,
    is_active boolean NOT NULL,
    created_at timestamp with time zone NOT NULL,
    updated_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_books_original_price CHECK ((original_price >= 0)),
    CONSTRAINT ck_books_sale_price CHECK (((sale_price >= 0) AND (sale_price <= original_price))),
    CONSTRAINT ck_books_stock_quantity CHECK ((stock_quantity >= 0))
);

CREATE TABLE public.categories (
    id uuid NOT NULL,
    name character varying(100) NOT NULL,
    slug character varying(120) NOT NULL,
    description text,
    created_at timestamp with time zone NOT NULL
);

CREATE TABLE public.inventory_logs (
    id uuid NOT NULL,
    book_id uuid NOT NULL,
    reference_code character varying(80),
    change_amount integer NOT NULL,
    action_type character varying(30) NOT NULL,
    stock_before integer NOT NULL,
    stock_after integer NOT NULL,
    created_at timestamp with time zone NOT NULL,
    CONSTRAINT ck_inv_logs_action_type CHECK (((action_type)::text = ANY ((ARRAY['RESERVE'::character varying, 'RELEASE'::character varying, 'ADMIN_ADJUST'::character varying])::text[])))
);

CREATE TABLE public.publishers (
    id uuid NOT NULL,
    name character varying(150) NOT NULL,
    slug character varying(160) NOT NULL,
    country character varying(80) NOT NULL,
    created_at timestamp with time zone NOT NULL
);

ALTER TABLE ONLY public.books
    ADD CONSTRAINT books_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT categories_name_key UNIQUE (name);

ALTER TABLE ONLY public.categories
    ADD CONSTRAINT categories_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.inventory_logs
    ADD CONSTRAINT inventory_logs_pkey PRIMARY KEY (id);

ALTER TABLE ONLY public.publishers
    ADD CONSTRAINT publishers_name_key UNIQUE (name);

ALTER TABLE ONLY public.publishers
    ADD CONSTRAINT publishers_pkey PRIMARY KEY (id);

CREATE INDEX ix_books_author ON public.books USING btree (author);

CREATE INDEX ix_books_category_id ON public.books USING btree (category_id);

CREATE UNIQUE INDEX ix_books_isbn ON public.books USING btree (isbn);

CREATE INDEX ix_books_publisher_id ON public.books USING btree (publisher_id);

CREATE UNIQUE INDEX ix_books_slug ON public.books USING btree (slug);

CREATE INDEX ix_books_title ON public.books USING btree (title);

CREATE UNIQUE INDEX ix_categories_slug ON public.categories USING btree (slug);

CREATE INDEX ix_inventory_logs_book_id ON public.inventory_logs USING btree (book_id);

CREATE UNIQUE INDEX ix_publishers_slug ON public.publishers USING btree (slug);

ALTER TABLE ONLY public.books
    ADD CONSTRAINT books_category_id_fkey FOREIGN KEY (category_id) REFERENCES public.categories(id);

ALTER TABLE ONLY public.books
    ADD CONSTRAINT books_publisher_id_fkey FOREIGN KEY (publisher_id) REFERENCES public.publishers(id);

ALTER TABLE ONLY public.inventory_logs
    ADD CONSTRAINT inventory_logs_book_id_fkey FOREIGN KEY (book_id) REFERENCES public.books(id);
