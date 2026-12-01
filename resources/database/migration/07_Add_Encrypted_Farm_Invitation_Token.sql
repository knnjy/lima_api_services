ALTER TABLE public.farm_invitation
ADD COLUMN IF NOT EXISTS token_ciphertext TEXT;
