/** Opens another website in this tab. In its own file so that tests can replace it. */
export function leaveTo(url: string) {
  window.location.assign(url);
}
