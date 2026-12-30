import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { z } from "zod";
import { useLogin, useRegister } from "../hooks/useAuth";
import { errorMessage } from "../services/api";

// These mirror the server rules for quick feedback. The server is the authority.
const email = z.email("Enter a valid email address");
const loginSchema = z.object({
  full_name: z.string(),
  email,
  password: z.string().min(1, "Enter your password"),
});
const registerSchema = z.object({
  full_name: z.string().trim().min(1, "Enter your name").max(100),
  email,
  password: z.string().min(10, "Use at least 10 characters").max(128),
});
type FormValues = z.infer<typeof loginSchema>;

interface FieldProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label: string;
  error?: string;
}

function Field({ label, error, id, ...input }: FieldProps) {
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      <input
        id={id}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? `${id}-error` : undefined}
        className="mt-1 w-full rounded-md border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-950"
        {...input}
      />
      {error && (
        <p id={`${id}-error`} className="mt-1 text-sm text-red-600 dark:text-red-400">
          {error}
        </p>
      )}
    </div>
  );
}

export default function AuthPage({ mode }: { mode: "login" | "register" }) {
  const isRegister = mode === "register";
  const loginMutation = useLogin();
  const registerMutation = useRegister();
  const mutation = isRegister ? registerMutation : loginMutation;
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(isRegister ? registerSchema : loginSchema),
    defaultValues: { full_name: "", email: "", password: "" },
  });

  const submit = handleSubmit(({ full_name, ...credentials }) => {
    if (isRegister) registerMutation.mutate({ full_name, ...credentials });
    else loginMutation.mutate(credentials);
  });

  return (
    <main className="mx-auto flex min-h-screen max-w-sm flex-col justify-center px-6">
      <Link to="/" className="text-2xl font-semibold text-blue-700 dark:text-cyan-400">
        AgentIQ
      </Link>
      <h1 className="mt-1 text-lg">{isRegister ? "Create your account" : "Sign in"}</h1>

      <form onSubmit={submit} noValidate className="mt-6 space-y-4">
        {isRegister && (
          <Field
            id="full_name"
            label="Name"
            autoComplete="name"
            error={errors.full_name?.message}
            {...register("full_name")}
          />
        )}
        <Field
          id="email"
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register("email")}
        />
        <Field
          id="password"
          label="Password"
          type="password"
          autoComplete={isRegister ? "new-password" : "current-password"}
          error={errors.password?.message}
          {...register("password")}
        />
        {mutation.isError && (
          <p role="alert" className="text-sm text-red-600 dark:text-red-400">
            {errorMessage(mutation.error)}
          </p>
        )}
        <button
          type="submit"
          disabled={mutation.isPending}
          className="w-full rounded-md bg-blue-600 py-2 font-medium text-white hover:bg-blue-700 disabled:opacity-60"
        >
          {isRegister ? "Create account" : "Sign in"}
        </button>
      </form>

      <p className="mt-4 text-sm">
        {isRegister ? "Already registered? " : "New here? "}
        <Link to={isRegister ? "/login" : "/register"} className="underline">
          {isRegister ? "Sign in" : "Create an account"}
        </Link>
      </p>
    </main>
  );
}
