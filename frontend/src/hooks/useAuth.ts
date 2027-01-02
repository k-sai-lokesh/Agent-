import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import * as api from "../services/api";
import type { User } from "../types/auth";

const ME = ["me"] as const;

export function useCurrentUser() {
  return useQuery({ queryKey: ME, queryFn: api.getCurrentUser, retry: 1 });
}

/** Store the new user and drop all cached data that belonged to the previous one. */
function useSwitchUser() {
  const client = useQueryClient();
  return (user: User | null) => {
    client.removeQueries({ predicate: (query) => query.queryKey[0] !== ME[0] });
    client.setQueryData(ME, user);
  };
}

export function useLogin() {
  const switchUser = useSwitchUser();
  return useMutation({ mutationFn: api.login, onSuccess: switchUser });
}

export function useRegister() {
  const switchUser = useSwitchUser();
  return useMutation({ mutationFn: api.register, onSuccess: switchUser });
}

export function useUpdateProfile() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: api.updateProfile,
    onSuccess: (user) => client.setQueryData(ME, user),
  });
}

export function useDeleteAccount() {
  const switchUser = useSwitchUser();
  return useMutation({ mutationFn: api.deleteAccount, onSuccess: () => switchUser(null) });
}

export function useLogout() {
  const switchUser = useSwitchUser();
  return useMutation({ mutationFn: api.logout, onSuccess: () => switchUser(null) });
}
