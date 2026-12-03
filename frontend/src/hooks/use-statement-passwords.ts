import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { StatementPasswordStatus } from "@/lib/types";

export const STATEMENT_PASSWORDS_KEY = ["statement-passwords"];

/** Issuers that have a saved statement password (values are never returned). */
export function useStatementPasswords() {
  return useQuery<StatementPasswordStatus[]>({
    queryKey: STATEMENT_PASSWORDS_KEY,
    queryFn: () => api.get<StatementPasswordStatus[]>("/statement-passwords"),
  });
}

/** Save or replace the statement password for one issuer. */
export function useSaveStatementPassword() {
  const queryClient = useQueryClient();

  return useMutation<void, Error, { issuer: string; password: string }>({
    mutationFn: ({ issuer, password }) =>
      api.put<void>(`/statement-passwords/${issuer}`, { password }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: STATEMENT_PASSWORDS_KEY });
    },
  });
}

/** Remove the saved statement password for one issuer. */
export function useDeleteStatementPassword() {
  const queryClient = useQueryClient();

  return useMutation<void, Error, { issuer: string; label: string }>({
    mutationFn: ({ issuer, label }) =>
      api.delete<void>(
        `/statement-passwords/${issuer}?label=${encodeURIComponent(label)}`
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: STATEMENT_PASSWORDS_KEY });
    },
  });
}
