import "./editActivity.css";
import {
  createMemo,
  createSignal,
  createStore,
  For,
  refresh,
  Show,
  snapshot,
  Store,
  storePath,
} from "solid-js";
import type { Activity } from "../../types";
import { useDataLayer } from "../../datalayer";
import { ActivitySchema } from "../../types";
import Dialog from "../../components/dialog";
import * as v from "valibot";
import { da } from "date-fns/locale";
import { JSX } from "@solidjs/web/jsx-runtime";

function SelectField<T, L, V>(props: {
  value: T | undefined;
  onChange: (value: T | undefined) => void;
  options: { [value: V]: T; [label: L]: string; disabled?: boolean }[];
  valueKey?: V extends string ? V : string;
  labelKey?: L extends string ? L : string;
  optionDisabled?: (option: {
    value: T;
    label: string;
    disabled?: boolean;
  }) => boolean;
  placeholder?: string;
}) {
  return (
    <>
      <select
        onChange={(e) => {
          props.onChange(
            props.options[Number((e.target as HTMLSelectElement).value)][
              props.valueKey ?? "value"
            ],
          );
        }}
      >
        {props.placeholder && (
          <option value="" disabled hidden selected={props.value === undefined}>
            {props.placeholder}
          </option>
        )}
        <For each={props.options}>
          {(option, index) => (
            <option
              value={index()}
              disabled={
                props.optionDisabled?.(option) ?? option?.disabled ?? false
              }
              selected={option.value === props.value}
            >
              {option[props.labelKey ?? "label"]}
            </option>
          )}
        </For>
      </select>
    </>
  );
}
class FormController<T extends v.GenericSchema<any>> {
  onSubmit: (value: v.InferInput<T>) => void | Promise<void>;
  schema: T;
  store: Store<v.InferInput<T>>;
  setStore: (setter: (store: Store<v.InferInput<T>>) => void) => void;
  errors: () => Record<string, string>;
  touched: Record<string, boolean>;
  Field: (fieldProps: {
    path: (string | number)[];
    children: (args: {
      value: () => any;
      error: () => string;
      touched: () => boolean;
      setValue: (newValue: any) => void;
    }) => JSX.Element;
  }) => JSX.Element;
  constructor({
    onSubmit,
    schema,
    defaultValues,
  }: {
    onSubmit: (value: v.InferInput<T>) => void | Promise<void>;
    schema: T;
    defaultValues?: () => v.InferInput<T>;
  }) {
    this.onSubmit = onSubmit;
    this.schema = schema;
    [this.store, this.setStore] = createStore<v.InferInput<T>>(
      () => defaultValues?.() ?? {},
      {},
    );
    this.touched = {};
    this.errors = createMemo(() => {
      const result = v.safeParse(this.schema, this.store);
      return result.success
        ? {}
        : (result.issues?.reduce(
            (acc, issue) => {
              const path = v.getDotPath(issue);
              if (path) {
                acc[path] = issue.message;
              }
              return acc;
            },
            {} as Record<string, string>,
          ) ?? {});
    });
    this.Field = (fieldProps: {
      path: (string | number)[];
      children: (args: {
        value: () => any;
        error: () => string;
        touched: () => boolean;
        setValue: (newValue: any) => void;
      }) => JSX.Element;
    }) => {
      const value = () =>
        fieldProps.path.reduce((acc, key) => acc?.[key], this.store) as any;
      const error = () => this.errors()[fieldProps.path.join(".")];
      const touched = () => this.touched[fieldProps.path.join(".")];
      const setValue = (newValue: any) => {
        this.touched[fieldProps.path.join(".")] = true;
        this.setStore((store) => {
          const copyPath = [...fieldProps.path];
          const lastKey = copyPath.pop()!;
          const target = copyPath.reduce(
            (acc, key): any => (acc[key] ??= typeof key === "number" ? [] : {}),
            store,
          );
          target[lastKey] = newValue;
        });

        let target = this.store;
        for (let i = 0; i < fieldProps.path.length - 1; i++) {
          target = target[fieldProps.path[i]];
        }
        target[fieldProps.path[fieldProps.path.length - 1]] = newValue;
      };
      return fieldProps.children({ value, error, touched, setValue });
    };
  }

  submit() {
    v.parse(this.schema, this.store);
    console.log("Submitting form with store:", snapshot(this.store));
    return this.onSubmit(this.store);
  }
  reset() {
    refresh(this.store);
    this.touched = {};
  }
}

export default function EditActivity(props: {
  activityId: string;
  onClose: () => void;
}) {
  if (!props.activityId) return null;

  const serverData = useDataLayer();

  const [activity, setActivity] = createStore<Activity>(
    () => serverData.data().activities[props.activityId],
    {},
  );
  const errors = createMemo(() => {
    const result = v.safeParse(ActivitySchema, activity);
    return result.success
      ? {}
      : (result.issues?.reduce(
          (acc, issue) => {
            const path = v.getDotPath(issue);
            if (path) {
              acc[path] = issue.message;
            }
            return acc;
          },
          {} as Record<string, string>,
        ) ?? {});
  });
  const ErrorMessage = (props: { path: string }) => {
    return (
      <Show when={errors()[props.path]}>
        <div class="error-message">{errors()[props.path]}</div>
      </Show>
    );
  };
  const ErrorMessage2 = (props: { message: string | false }) => {
    return (
      <Show when={props.message}>
        <div class="error-message">{props.message}</div>
      </Show>
    );
  };

  const formManager = new FormController({
    defaultValues: () => serverData.data().activities[props.activityId],
    schema: ActivitySchema,
    onSubmit: (values) => {
      fetch("/api/table/updateActivity", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify(values),
      }).finally(() => {
        console.log("Activity save attempt finished");
        document.startViewTransition?.(() => serverData.refresh());
        props.onClose();
      });
    },
  });
  return (
    <Dialog title="Editing activity">
      <form class="edit-activity-form">
        <label for="activity-name">Activity Name:</label>
        <div>
          <formManager.Field
            path={["name"]}
            children={({ value, error, touched, setValue }) => (
              <>
                <input
                  type="text"
                  id="activity-name"
                  value={value() ?? ""}
                  onInput={(e) =>
                    setValue((e.target as HTMLInputElement).value)
                  }
                />
                <ErrorMessage2 message={touched() && error()} />
              </>
            )}
          />
        </div>

        <label for="activity-start">Activity Start:</label>
        <div>
          <formManager.Field
            path={["activity_start"]}
            children={({ value, error, touched, setValue }) => (
              <>
                <input
                  type="datetime-local"
                  id="activity-start"
                  value={value() ?? ""}
                  onInput={(e) =>
                    setValue((e.target as HTMLInputElement).value)
                  }
                />
                <ErrorMessage2 message={error()} />
              </>
            )}
          />
        </div>
        <label for="activity-finish">Activity Finish:</label>
        <div>
          <formManager.Field
            path={["activity_finish"]}
            children={({ value, error, touched, setValue }) => (
              <>
                <input
                  type="datetime-local"
                  id="activity-finish"
                  value={value() ?? ""}
                  onInput={(e) =>
                    setValue((e.target as HTMLInputElement).value)
                  }
                />
                <ErrorMessage2 message={error()} />
              </>
            )}
          />
        </div>

        <label for="activity-location">Activity Location:</label>
        <div>
          <formManager.Field
            path={["location_id"]}
            children={({ value, error, touched, setValue }) => (
              <>
                <SelectField
                  options={serverData.data().locations.map((loc) => ({
                    value: loc.id ?? "",
                    label: loc.name,
                  }))}
                  value={value() ?? undefined}
                  onChange={(value) => setValue(value ?? null)}
                  placeholder="Select location"
                />
                <ErrorMessage2 message={touched() && error()} />
              </>
            )}
          />
        </div>

        <label for="assigned-staff">Assigned Staff:</label>
        <div class="assigned-staff-container">
          <For each={activity.assignments}>
            {(assignment, index) => (
              <formManager.Field
                path={["assignments", index(), "staff_id"]}
                children={({ value, error, touched, setValue }) => (
                  <>
                    <SelectField
                      options={serverData.data().staff.map((staff) => ({
                        value: staff.id ?? "",
                        label: staff.name,
                        disabled: activity.assignments.some(
                          (a) => a.staff_id === staff.id && a !== assignment,
                        ),
                      }))}
                      value={value() ?? undefined}
                      // isOptionDisabled={(staff) =>
                      //   activity.assignments.some(
                      //     (a) => a.staff?.id === staff.id && a !== assignment,
                      //   )
                      // }
                      onChange={(value) => setValue(value ?? null)}
                      placeholder="Select staff"
                    />
                    <button type="button" onClick={() => setValue(null)}>
                      Remove
                    </button>
                    <ErrorMessage2 message={touched() && error()} />
                  </>
                )}
              />
            )}
          </For>
          <div></div>
          <button
            type="button"
            onClick={() =>
              setActivity((prev) => {
                prev.assignments.push({
                  id: -1,
                  clash: false,
                });
              })
            }
          >
            Add
          </button>
        </div>
      </form>
      <button type="button" onClick={props.onClose}>
        Close
      </button>
      <button type="button" onClick={() => formManager.submit()}>
        Save
      </button>
    </Dialog>
  );
}
