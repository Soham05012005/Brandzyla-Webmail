export type SignInCredentials = {
  email: string;
  password: string;
};

export interface AuthService {
  signIn(credentials: SignInCredentials): Promise<void>;
  signOut(): Promise<void>;
}
