export interface User {
  id: string;
  email: string;
  full_name: string;
  created_at: string;
}

export interface Session {
  id: string;
  created_at: string;
  expires_at: string;
  current: boolean;
}

export interface LoginData {
  email: string;
  password: string;
}

export interface RegisterData extends LoginData {
  full_name: string;
}
