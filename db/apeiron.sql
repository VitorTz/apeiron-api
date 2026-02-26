-- ============================================================================
-- APEIRON - SCHEMA COMPLETO (V1.0)
-- Rede social
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
CREATE EXTENSION IF NOT EXISTS "citext";


-- ============================================================================
-- TYPES
-- ============================================================================


DO $$ BEGIN
    CREATE TYPE entity_status AS ENUM ('HOLOGRAM', 'BIOLOGICAL', 'CELESTIAL');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;

DO $$ BEGIN
    CREATE TYPE artifact_type AS ENUM ('TEXT', 'IMAGE', 'VIDEO', 'LINK', 'POLL', 'PRODUCT');
EXCEPTION
    WHEN duplicate_object THEN null;
END $$;


-- ============================================================================
-- FUNCTIONS
-- ============================================================================

CREATE OR REPLACE FUNCTION uuid_generate_v7()
RETURNS uuid
AS $$
DECLARE
    -- Variable to hold the current timestamp in milliseconds
    v_timestamp bigint;
    -- Variable to hold cryptographic random bytes
    v_random_bytes bytea;
    -- Variable to hold the hex string representation
    v_random_hex text;
BEGIN
    -- 1. Extract current epoch time in milliseconds
    v_timestamp := (EXTRACT(EPOCH FROM clock_timestamp()) * 1000)::bigint;
    
    -- 2. Generate 10 random bytes (which translates to 20 hex characters)
    v_random_bytes := gen_random_bytes(10);
    v_random_hex := encode(v_random_bytes, 'hex');
    
    -- 3. Assemble the UUID v7 string components:
    --    - 48 bits: timestamp in hex (padded to 12 chars)
    --    - 4 bits: version identifier ('7')
    --    - 12 bits: random sequence (3 chars)
    --    - 4 bits: variant identifier ('a')
    --    - 60 bits: random sequence (15 chars)
    RETURN (
        lpad(to_hex(v_timestamp), 12, '0') ||
        '7' ||
        substr(v_random_hex, 1, 3) ||
        'a' || 
        substr(v_random_hex, 4, 15)
    )::uuid;
END;
$$ LANGUAGE plpgsql VOLATILE PARALLEL SAFE;


-- ============================================================================
-- DROPS
-- ============================================================================

-- DROP TABLE IF EXISTS users CASCADE;
-- DROP TABLE IF EXISTS ledger_lines CASCADE;
-- DROP TABLE IF EXISTS personas CASCADE;
-- DROP TABLE IF EXISTS accounts CASCADE;
-- DROP TABLE IF EXISTS transactions CASCADE;
-- DROP TABLE IF EXISTS refresh_tokens CASCADE;
-- DROP TABLE IF EXISTS universes CASCADE;
-- DROP TABLE IF EXISTS user_verifications CASCADE;

-- ============================================================================
-- ACCOUNTS
-- ============================================================================

CREATE TABLE IF NOT EXISTS accounts (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v7(),
    user_id UUID UNIQUE, -- Nullable para contas do sistema
    type VARCHAR(20) NOT NULL, -- 'USER', 'LIQUIDITY_POOL', 'PLATFORM_REVENUE'
    balance BIGINT NOT NULL DEFAULT 0,
    version BIGINT NOT NULL DEFAULT 0, -- Optimistic Locking
    created_at TIMESTAMPTZ DEFAULT NOW(),    
    CONSTRAINT check_positive_balance CHECK (balance >= 0 OR type = 'LIQUIDITY_POOL')
);

-- ============================================================================
-- TRANSACTIONS
-- ============================================================================
CREATE TABLE IF NOT EXISTS transactions (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v7(),
    idempotency_key VARCHAR(255) UNIQUE NOT NULL,
    description TEXT,
    metadata JSONB, -- Detalhes extras (ex: id do produto comprado)
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- LEDGER LINES
-- A soma de 'amount' para um mesmo transaction_id DEVE ser 0.
-- ============================================================================
CREATE TABLE IF NOT EXISTS ledger_lines (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v7(),
    transaction_id UUID NOT NULL,
    account_id UUID NOT NULL,
    amount BIGINT NOT NULL, -- Positivo (Crédito) ou Negativo (Débito)
    created_at TIMESTAMPTZ DEFAULT NOW(),
    FOREIGN KEY (account_id) REFERENCES accounts(id),
    FOREIGN KEY (transaction_id) REFERENCES transactions(id)
);

-- Índices para auditoria rápida
CREATE INDEX IF NOT EXISTS idx_ledger_account ON ledger_lines(account_id);
CREATE INDEX IF NOT EXISTS idx_ledger_tx ON ledger_lines(transaction_id);


-- ============================================================================
-- USERS
-- ============================================================================

CREATE TABLE IF NOT EXISTS users (
    id UUID PRIMARY KEY,
    username CITEXT NOT NULL,
    email CITEXT NOT NULL,
    password_hash TEXT NOT NULL, -- Bcrypt/Argon2
    birth_date DATE NOT NULL, -- Obrigatório para cálculo de idade (+18)
    status entity_status NOT NULL DEFAULT 'HOLOGRAM',
    gravity BIGINT DEFAULT 0, -- A "Gravidade" acumulada (Karma)
    is_active BOOLEAN NOT NULL DEFAULT TRUE, -- False = Banido (Singularidade)
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT users_username_key UNIQUE (username),
    CONSTRAINT users_email_key UNIQUE (email),
    CONSTRAINT check_username_length CHECK (length(username) >= 3 AND length(username) <= 32),
    CONSTRAINT check_email_length CHECK (length(email) >= 3 AND length(email) <= 256)
);


CREATE TABLE IF NOT EXISTS refresh_tokens (
    id UUID PRIMARY KEY,
    user_id UUID NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    revoked BOOLEAN DEFAULT FALSE,
    family_id UUID NOT NULL,
    replaced_by UUID REFERENCES refresh_tokens(id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE ON UPDATE CASCADE
);


CREATE INDEX IF NOT EXISTS idx_refresh_token_users ON refresh_tokens(user_id);
CREATE INDEX IF NOT EXISTS idx_refresh_token_family ON refresh_tokens(family_id);
CREATE INDEX IF NOT EXISTS idx_refresh_tokens_active_family ON refresh_tokens(family_id) WHERE revoked = FALSE;
CREATE INDEX IF NOT EXISTS idx_refresh_tokens_expires_at ON refresh_tokens (expires_at);


CREATE TABLE IF NOT EXISTS user_verifications (
    user_id UUID PRIMARY KEY,
    real_name TEXT,
    cpf_hash TEXT,
    phone TEXT,
    selfie_url TEXT,
    photos_docs_urls TEXT[],
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    CONSTRAINT check_real_name_length CHECK (length(real_name) >= 3 AND length(real_name) <= 256)
);

CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_status ON users(status);

-- ============================================================================
-- UNIVERSES
-- ============================================================================

CREATE TABLE IF NOT EXISTS universes (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE, -- Logos, Eros, Techne...
    slug TEXT NOT NULL UNIQUE, -- logos, eros, techne (para URLs)
    descr TEXT NOT NULL,
    meaning TEXT NOT NULL,
    color_hex TEXT NOT NULL, -- A frequência visual (#FFFFFF, #FF0000)
    icon_url TEXT, 
    is_restricted BOOLEAN NOT NULL DEFAULT FALSE, -- TRUE para Eros (+18)
    requires_kyc BOOLEAN NOT NULL DEFAULT FALSE, -- Se precisa de doc verificado
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- GALAXIES
-- ============================================================================

CREATE TABLE IF NOT EXISTS galaxies (
    id UUID PRIMARY KEY,
    universe_id INTEGER NOT NULL REFERENCES universes(id) ON DELETE CASCADE,
    creator_id UUID NOT NULL REFERENCES users(id), -- O Demiurgo (Criador)
    
    -- Identidade
    name VARCHAR(50) NOT NULL, -- Ex: "Python Brasil"
    slug VARCHAR(60) NOT NULL UNIQUE, -- Ex: "techne/python-brasil"
    description TEXT,
    icon_url TEXT, -- O Avatar da Galáxia
    cover_url TEXT, -- O Banner (Nebulosa de fundo)
    
    -- Física da Galáxia
    is_nsfw BOOLEAN NOT NULL DEFAULT FALSE, -- Pode ser NSFW mesmo num universo Safe
    is_official BOOLEAN NOT NULL DEFAULT FALSE, -- Galáxias criadas pela staff da Apeiron
    is_private BOOLEAN NOT NULL DEFAULT FALSE, -- Se TRUE, precisa de convite (Buraco Negro)
    
    -- Métricas de Gravidade (Denormalizadas para performance)
    total_stars BIGINT DEFAULT 0, -- Número de Posts
    total_planets BIGINT DEFAULT 0, -- Número de Membros
    
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),

    -- Constraints
    CONSTRAINT check_galaxy_name_len CHECK (length(name) >= 3)
);

-- ============================================================================
-- PERSONAS
-- ============================================================================
-- Um usuário tem UMA persona por Universo.
CREATE TABLE IF NOT EXISTS personas (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v7(),
    user_id UUID NOT NULL,
    universe_id INTEGER NOT NULL,    
    nickname CITEXT NOT NULL,
    bio TEXT,
    avatar_url TEXT,
    gravity BIGINT NOT NULL DEFAULT 0, -- Reputação específica DESTE universo
    role TEXT DEFAULT 'WANDERER', -- 'WANDERER', 'CITIZEN', 'RULER'
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),    
    CONSTRAINT unique_user_per_universe UNIQUE (user_id, universe_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (universe_id) REFERENCES universes(id) ON DELETE CASCADE,
    CONSTRAINT check_nickname_length CHECK (length(nickname) >= 3 AND length(nickname) <= 32),
    CONSTRAINT check_bio_length CHECK (bio IS NULL OR length(bio) >= 3 AND length(bio) <= 2048)
);

-- Índices para o "Shift" rápido
CREATE INDEX IF NOT EXISTS idx_personas_user ON personas(user_id);
CREATE INDEX IF NOT EXISTS idx_personas_universe ON personas(universe_id);
-- Índice composto para buscas de autoridade (Quem tem mais gravidade no Logos?)
CREATE INDEX IF NOT EXISTS idx_personas_gravity ON personas(universe_id, gravity DESC);


-- ============================================================================
-- ARTIFACTS
-- ============================================================================

CREATE TABLE IF NOT EXISTS artifacts (    
    id UUID PRIMARY KEY, -- The Core ID: Passed from Python (UUID v7)

    -- The Origin
    user_id UUID NOT NULL,
    universe_id INTEGER NOT NULL,
    galaxy_id UUID, -- Optional
    
    -- The Structure (Twitter vs Reddit)
    -- Changed to UUID to match artifact id
    parent_id UUID, 
    quoted_artifact_id UUID, 
    
    -- The Content
    title TEXT, 
    content TEXT, 
    media_urls JSONB DEFAULT '[]'::jsonb, 
    
    type artifact_type NOT NULL DEFAULT 'TEXT',
    
    -- The Physics (Engagement)
    gravity BIGINT NOT NULL DEFAULT 0, 
    views_count BIGINT NOT NULL DEFAULT 0,
    reply_count INTEGER NOT NULL DEFAULT 0,
    repost_count INTEGER NOT NULL DEFAULT 0,
    
    -- Control Flags
    is_nsfw BOOLEAN DEFAULT FALSE, 
    is_pinned BOOLEAN DEFAULT FALSE,
    is_locked BOOLEAN DEFAULT FALSE, 
    
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    
    -- Integrity Constraints
    CONSTRAINT check_title CHECK ((universe_id = 0 AND title IS NULL) OR (universe_id > 0 AND length(title) <= 256) AND length(title) >= 3),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (universe_id) REFERENCES universes(id) ON DELETE CASCADE,
    FOREIGN KEY (galaxy_id) REFERENCES galaxies(id) ON DELETE CASCADE,
    FOREIGN KEY (parent_id) REFERENCES artifacts(id) ON DELETE CASCADE,
    FOREIGN KEY (quoted_artifact_id) REFERENCES artifacts(id) ON DELETE CASCADE
);

-- INDICES (Performance Lifeblood)

-- 1. Kairos Feed (Twitter Style): Reverse Chronological, filtering NSFW if needed
CREATE INDEX IF NOT EXISTS idx_artifacts_kairos_feed ON artifacts(universe_id, created_at DESC) 
WHERE universe_id = 0 AND parent_id IS NULL;

-- 2. Universe Feed (Reddit Style): Ordered by Gravity (Hot)
CREATE INDEX IF NOT EXISTS idx_artifacts_universe_hot ON artifacts(universe_id, gravity DESC, created_at DESC)
WHERE universe_id > 0 AND parent_id IS NULL;

-- 3. Galaxy Feed (Subreddit): Filtered by Galaxy
CREATE INDEX IF NOT EXISTS idx_artifacts_galaxy ON artifacts(galaxy_id, created_at DESC);

-- 4. Comment Threads Search
CREATE INDEX IF NOT EXISTS idx_artifacts_parent ON artifacts(parent_id);


-- ============================================================================
-- INSERTIONS
-- ============================================================================
INSERT INTO universes (
    id, 
    name, 
    slug, 
    color_hex, 
    descr,
    meaning,
    is_restricted, 
    requires_kyc
)
VALUES
    -- 1. A Mente Racional
    (1, 
     'Logos', 
     'logos', 
     '#FFFFFF', 
     'A ordem. Discussões filosóficas, Literatura em geral, Xadrez e Debates Acadêmicos.', 
     'Do Grego (Λόγος): Significa "Palavra", "Razão" ou "Plano Divino". É o princípio da ordem e do conhecimento.', 
     FALSE, FALSE),

    -- 2. A Mente Técnica
    (2, 
     'Techne', 
     'techne', 
     '#00FF99', 
     'A Mente Técnica. Programação, Hardware, IA, Cybersegurança, DIY, e a cultura Hacker/Maker.', 
     'Do Grego (Τέχνη): Significa "Arte", "Ofício" ou "Habilidade Técnica". A raiz de toda tecnologia.', 
     FALSE, FALSE),

    -- 3. A Mente Artística
    (3, 
     'Aisthesis', 
     'aisthesis', 
     '#A020F0', 
     'A Mente Artística. Pintura, Fotografia, Design Gráfico, Produção Musical, Moda e Arquitetura.', 
     'Do Grego (Αἴσθησις): Significa "Sensação" ou "Percepção". É a origem da palavra Estética.', 
     FALSE, FALSE),

    -- 4. A Ambição
    (4, 
     'Oikos', 
     'oikos', 
     '#FFD700', 
     'A Ambição. Day Trade, Criptoativos, Empreendedorismo, Carreira Corporativa e Startups.', 
     'Do Grego (Oἶκος): Significa "Casa", "Família" ou "Patrimônio". É a raiz da palavra Economia (Oikonomia).', 
     FALSE, FALSE),

    -- 5. A Fantasia
    (5, 
     'Otaku', 
     'otaku', 
     '#FF4500', 
     'Mundos imaginados. Discussões sobre Animes, Hqs, Mangás, RPG de Mesa, Cosplay e Games.', 
     'Do Japonês (オタク): Termo honorífico para "Sua Casa", que evoluiu para designar o fã obsessivo por cultura pop.', 
     FALSE, FALSE),

    -- 6. A Biologia
    (6, 
     'Soma', 
     'soma', 
     '#50C878', 
     'O Templo do Corpo. Musculação, Calistenia, Nutrição, Biohacking, Nootrópicos e Longevidade.', 
     'Do Grego (Σῶμα): Significa "Corpo", distinto da alma ou da mente. A matéria física do ser.', 
     FALSE, FALSE),

    -- 7. A Vida Real
    (7, 
     'Gaia', 
     'gaia', 
     '#4682B4', 
     'Nosso chão, nossa sustentação, o fim da queda em direção ao caos. Aqui é o lugar para a vida real, para conversas leves, para criar amizades e para acolhimento.',
     'Da Mitologia Grega (Γαῖα): A Mãe Terra. A personificação do planeta e da natureza geradora.', 
     FALSE, FALSE),

    -- 8. A Civilização
    (8, 
     'Polis', 
     'polis', 
     '#708090', 
     'A Arena Pública. O choque de ideias que move nações. Política, Geopolítica, História, Sociologia e Ativismo.', 
     'Do Grego (Πόλις): Significa "Cidade-Estado". A origem da palavra Política e Polícia.', 
     FALSE, FALSE),

    -- 9. O Instinto (+18)
    (9, 
     'Eros', 
     'eros', 
     '#DC143C', 
     'O Abismo do Desejo. Aqui você pode explorar sua sexualidade sem julgamentos. Conteúdo Sensual, Serviços +18, Fetiches e a exploração da intimidade humana.',
     'Do Grego (Ἔρως): O Deus do Amor, da atração sexual e da paixão avassaladora.', 
     TRUE, TRUE), -- Restrito!

    -- 10. O Oculto (Mundano)
    (10, 
     'Gnosis', 
     'gnosis', 
     '#1C1C1C', -- Ajustei para um cinza quase preto para não sumir no fundo preto
     'O Conhecimento Proibido. O que se esconde nas sombras? Teorias da Conspiração, Ufologia, True Crime, Deep Web e Mistérios não resolvidos.', 
     'Do Grego (Γνῶσις): Significa "Conhecimento", geralmente de natureza espiritual ou secreta.', 
     FALSE, FALSE),

    -- 11. O Universo Físico
    (11, 
     'Cosmos', 
     'cosmos', 
     '#191970', 
     'A Fronteira Final. O olhar para as estrelas. Astronomia, Astrofísica, Exploração Espacial, Física e Futurismo Científico.', 
     'Do Grego (Κόσμος): Significa "Ordem" ou "Mundo". O oposto do Caos.', 
     FALSE, FALSE),

    -- 12. O Universo Etéreo
    (12, 
     'Spiritus', 
     'spiritus', 
     '#8A2BE2', 
     'A Conexão Invisível. O sagrado e o místico. Astrologia, Tarot, Hermetismo, Meditação, Teologia, Religiosidade e Espiritualidade.', 
     'Do Latim: Significa "Sopro", "Respiração" ou "Espírito". A essência imaterial da vida.', 
     FALSE, FALSE),

    -- 13. O Caos Criativo (NOVO)
    (13, 
     'Momos', 
     'momos', 
     '#FFFF00', -- Amarelo Elétrico (Atenção/Loucura)
     'A Sátira Sagrada. Onde o riso é a arma contra o absurdo. Memes, Shitpost, Ironia e Crítica Social.', 
     'Do Grego (Μῶμος): O Deus da Sátira, da Zombaria e da Crítica. Aquele que aponta as falhas dos deuses.', 
     FALSE, FALSE),

    (0, 
     'Kairos', 
     'kairos', 
     '#00FFFF', -- Ciano Elétrico (Energia Pura)
     'O Agora Absoluto. O fluxo temporal onde pensamentos são relâmpagos. Efemeridade, velocidade e o pulso do momento presente.', 
     'Do Grego (Kairos): O "Momento Oportuno". O tempo qualitativo e não linear. A chance que passa e não volta.', 
     FALSE, 
     FALSE
    )

ON CONFLICT 
    (id) 
DO UPDATE SET
    name = EXCLUDED.name,
    slug = EXCLUDED.slug,
    descr = EXCLUDED.descr,
    meaning = EXCLUDED.meaning,
    color_hex = EXCLUDED.color_hex,
    is_restricted = EXCLUDED.is_restricted,
    requires_kyc = EXCLUDED.requires_kyc;