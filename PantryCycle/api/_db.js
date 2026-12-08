import { Pool } from 'pg';

// One shared pool. Prefer a full connection string (Neon / Vercel set
// DATABASE_URL or POSTGRES_URL); fall back to the old DB_* variables.
const connectionString = process.env.DATABASE_URL || process.env.POSTGRES_URL;
const ssl = process.env.DB_SSL === 'false' ? false : { rejectUnauthorized: false };

export const pool = connectionString
  ? new Pool({ connectionString, ssl, max: 3 })
  : new Pool({
      host: process.env.DB_HOST,
      port: process.env.DB_PORT || 5432,
      database: process.env.DB_NAME,
      user: process.env.DB_USER,
      password: process.env.DB_PASSWORD,
      ssl,
      max: 3,
    });
