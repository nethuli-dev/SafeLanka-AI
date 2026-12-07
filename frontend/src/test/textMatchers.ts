/**
 * Match the element whose full text is exactly `text`, even when the text is
 * split across child elements (e.g. an answer whose "[1]" is a link). The
 * deepest such element matches, so ancestors with the same text do not.
 */
export function hasExactText(text: string) {
  return (_content: string, element: Element | null): boolean =>
    element?.textContent === text && ![...element.children].some((child) => child.textContent === text)
}
