// The bundled react-icons release still refers to the global JSX namespace.
declare namespace JSX {
  type Element = import("react").JSX.Element;
}
