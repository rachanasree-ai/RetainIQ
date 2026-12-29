import { useMutation, useQueryClient } from "@tanstack/react-query";

import { describeError } from "../api/client";
import { useToast } from "./toast";

/** Change something on the server, load the page data again, and say what happened. */
export function useAction<Input = void, Result = unknown>(
  action: (input: Input) => Promise<Result>,
  describe: (result: Result) => string,
) {
  const queryClient = useQueryClient();
  const toast = useToast();
  return useMutation({
    mutationFn: action,
    onSuccess: async (result) => {
      await queryClient.invalidateQueries();
      toast(describe(result));
    },
    onError: (error) => toast(describeError(error)),
  });
}
