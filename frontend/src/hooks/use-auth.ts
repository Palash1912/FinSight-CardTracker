import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import { clearToken, setToken } from "@/lib/auth";
import type { AuthResponse } from "@/lib/types";

interface Credentials {
  email: string;
  password: string;
}

interface SignupPayload extends Credentials {
  display_name?: string;
}

/** Log in and store the session token. */
export function useLogin() {
  return useMutation<AuthResponse, Error, Credentials>({
    mutationFn: (body) => api.post<AuthResponse>("/auth/login", body),
    onSuccess: (res) => setToken(res.token),
  });
}

/** Create an account and store the session token. */
export function useSignup() {
  return useMutation<AuthResponse, Error, SignupPayload>({
    mutationFn: (body) => api.post<AuthResponse>("/auth/signup", body),
    onSuccess: (res) => setToken(res.token),
  });
}

interface ResetPayload {
  email: string;
  recovery_code: string;
  new_password: string;
}

/** Set a new password with the recovery code. Signs in again with the new code issued. */
export function useResetPassword() {
  return useMutation<AuthResponse, Error, ResetPayload>({
    mutationFn: (body) => api.post<AuthResponse>("/auth/reset-password", body),
    onSuccess: (res) => setToken(res.token),
  });
}

/** End the session on the server, forget the token and drop cached data. */
export function useLogout() {
  const queryClient = useQueryClient();

  return useMutation<void, Error, void>({
    mutationFn: () => api.post<void>("/auth/logout"),
    onSettled: () => {
      clearToken();
      queryClient.clear();
    },
  });
}

/** Issue a new recovery code. Needs the current password; the old code stops working. */
export function useRegenerateRecoveryCode() {
  return useMutation<{ recovery_code: string }, Error, { password: string }>({
    mutationFn: (body) =>
      api.post<{ recovery_code: string }>("/auth/recovery-code", body),
  });
}
